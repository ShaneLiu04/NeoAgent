"""Regression tests for the full-repository code review (security, integrity, correctness).

Each test pins one defect found in review so it cannot silently return.
"""

from __future__ import annotations

import difflib
import http.client
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from neoagent.devops.config import DevOpsConfig
from neoagent.devops.engine import DevOpsEngine
from neoagent.devops.gates import HealthSample
from neoagent.devops.ledger import AuditChainTamperedError, DevOpsLedger, LedgerError, LoopNotFound
from neoagent.devops.metrics import compute_devops_metrics
from neoagent.devops.models import LoopRecord, RiskTier, Stage
from neoagent.devops.privacy import PrivacyPolicyConfig, scan_line_privacy
from neoagent.devops.proc import run_bounded, split_command
from neoagent.devops.review import ReviewProtocol, SecurityReviewer, invert_diff
from neoagent.devops.reviewers import StaticASTReviewer, parse_diff
from neoagent.devops.standards.inspector import CleanCodeReviewer
from neoagent.devops.standards.stack import parse_clean_code_check


def mk_diff(path: str, old: str, new: str, *, new_path: str | None = None) -> str:
    dst = new_path or path
    body = difflib.unified_diff(
        old.splitlines(), new.splitlines(), f"a/{path}", f"b/{dst}", lineterm="", n=2
    )
    return f"diff --git a/{path} b/{dst}\n" + "\n".join(body) + "\n"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def _init_repo(path: Path, branch: str = "main") -> None:
    _git(path, "init", "-b", branch)
    _git(path, "config", "user.email", "ci@example.org")
    _git(path, "config", "user.name", "CI Bot")
    (path / "app.py").write_text("def health() -> str:\n    return 'ok'\n", encoding="utf-8")
    _git(path, "add", ".")
    _git(path, "commit", "-m", "init")


# ── Bounded subprocess execution ─────────────────────────────────────────────


class TestBoundedProcess:
    def test_timeout_kills_the_whole_process_tree(self, tmp_path: Path):
        code = (
            "import subprocess, sys, time;"
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']);"
            "time.sleep(60)"
        )
        t0 = time.monotonic()
        res = run_bounded([sys.executable, "-c", code], cwd=tmp_path, timeout=2)
        assert res.timed_out and res.returncode == 124
        assert time.monotonic() - t0 < 20  # grandchild must not keep the call alive

    def test_missing_binary_is_reported_not_raised(self, tmp_path: Path):
        res = run_bounded(["definitely-not-a-binary-xyz"], cwd=tmp_path, timeout=5)
        assert res.returncode == 127

    @pytest.mark.skipif(os.name != "nt", reason="Windows tokenization keeps quotes")
    def test_windows_split_strips_quotes_but_keeps_backslashes(self):
        assert split_command(r'"C:\Program Files\x.exe" rollout "{version}"') == [
            r"C:\Program Files\x.exe",
            "rollout",
            "{version}",
        ]


# ── Desktop control plane hardening ──────────────────────────────────────────


@pytest.fixture()
def studio(tmp_path: Path):
    from neoagent.desktop.server import create_desktop_server
    from neoagent.skills.registry import SkillRegistry

    _init_repo(tmp_path)
    srv = create_desktop_server(workspace_root=tmp_path, skill_registry=SkillRegistry(roots=[]))
    srv.start_background()
    yield srv
    srv.shutdown()


def _request(srv, method: str, path: str, body: bytes = b"", headers: dict[str, str] | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=10)
    conn.request(method, path, body=body, headers=headers or {})
    resp = conn.getresponse()
    data = resp.read()
    conn.close()
    return resp.status, data


class TestDesktopRequestGuard:
    def test_foreign_host_header_is_rejected(self, studio):
        status, _ = _request(studio, "GET", "/api/health", headers={"Host": "evil.example:1234"})
        assert status == 403

    def test_cross_origin_post_is_rejected(self, studio):
        status, _ = _request(
            studio,
            "POST",
            "/api/init",
            b"{}",
            {"Content-Type": "application/json", "Origin": "http://evil.example"},
        )
        assert status == 403

    def test_text_plain_post_is_rejected(self, studio):
        status, _ = _request(studio, "POST", "/api/init", b"{}", {"Content-Type": "text/plain"})
        assert status == 415

    def test_same_origin_json_post_is_allowed(self, studio):
        status, _ = _request(
            studio,
            "POST",
            "/api/init",
            b"{}",
            {"Content-Type": "application/json", "Origin": studio.url},
        )
        assert status == 200

    def test_proposal_id_traversal_is_rejected(self, studio):
        body = json.dumps({"proposal_id": "../../loops/x"}).encode()
        status, data = _request(
            studio, "POST", "/api/harness/evolution/approve", body, {"Content-Type": "application/json"}
        )
        assert status == 400 and b"Invalid proposal id" in data

    def test_acceptance_never_runs_a_command_from_the_body(self, studio, monkeypatch):
        seen: dict[str, object] = {}

        def fake_run_acceptance(self, loop, **kwargs):
            seen.update(kwargs)
            from neoagent.devops.engine import StepResult

            return StepResult(0, loop.stage.value, "ok")

        monkeypatch.setattr(DevOpsEngine, "run_acceptance", fake_run_acceptance)
        hdr = {"Content-Type": "application/json"}
        _, raw = _request(studio, "POST", "/api/loops", json.dumps({"title": "x"}).encode(), hdr)
        lid = json.loads(raw)["loop"]["id"]
        body = json.dumps({"action": "acceptance", "cmd": "echo pwned"}).encode()
        status, _ = _request(studio, "POST", f"/api/loops/{lid}/action", body, hdr)
        assert status == 200
        assert "acceptance_cmd" not in seen

    def test_git_option_injection_via_base_is_rejected(self, studio):
        body = json.dumps({"title": "x", "from_git": True, "base": "--output=/tmp/pwn"}).encode()
        status, data = _request(studio, "POST", "/api/loops", body, {"Content-Type": "application/json"})
        assert status == 400 and b"Invalid base ref" in data


# ── Ledger integrity ─────────────────────────────────────────────────────────


class TestLedgerIntegrity:
    def test_concurrent_creates_get_distinct_ids_and_keep_the_chain(self, tmp_path: Path):
        ledger = DevOpsLedger(tmp_path)
        barrier = threading.Barrier(12)
        ids: list[str] = []
        lock = threading.Lock()

        def worker() -> None:
            barrier.wait()
            lp = DevOpsLedger(tmp_path).create("t")
            with lock:
                ids.append(lp.id)

        threads = [threading.Thread(target=worker) for _ in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert len(set(ids)) == 12
        assert len(list(ledger.loops_dir.glob("L*.json"))) == 12
        assert ledger.verify_audit_chain()[0] is True

    def test_deleting_a_loop_never_recycles_a_live_id(self, tmp_path: Path):
        ledger = DevOpsLedger(tmp_path)
        a, _b, c = (ledger.create(f"t{i}") for i in range(3))
        ledger.path(a.id).unlink()
        d = ledger.create("t3")
        assert d.id != c.id and d.id.endswith("-004")

    def test_loop_id_with_trailing_newline_is_rejected(self, tmp_path: Path):
        with pytest.raises(LoopNotFound):
            DevOpsLedger(tmp_path).path("L20260101-001\n")

    def test_corrupt_tail_refuses_to_extend_the_chain(self, tmp_path: Path):
        ledger = DevOpsLedger(tmp_path)
        lp = ledger.create("t")
        with ledger.events_path.open("a", encoding="utf-8") as fh:
            fh.write('{"truncated": ')
        with pytest.raises(AuditChainTamperedError):
            ledger.log_event(lp, "x")

    def test_dashboards_report_tampering_instead_of_crashing(self, tmp_path: Path):
        eng = DevOpsEngine(tmp_path, DevOpsConfig())
        eng.new_loop("t", files=["a.py"])
        lines = eng.ledger.events_path.read_text(encoding="utf-8").splitlines()
        tampered = json.loads(lines[0])
        tampered["kind"] = "forged"
        eng.ledger.events_path.write_text(json.dumps(tampered) + "\n", encoding="utf-8")
        assert eng.metrics_snapshot()["audit_chain_verified"] is False

    def test_corrupt_loop_file_names_the_file(self, tmp_path: Path):
        ledger = DevOpsLedger(tmp_path)
        ledger.init()
        (ledger.loops_dir / "L20260101-009.json").write_text("{", encoding="utf-8")
        with pytest.raises(LedgerError, match="L20260101-009"):
            ledger.list_all()

    def test_rework_drops_approvals_given_for_the_previous_diff(self, tmp_path: Path):
        ledger = DevOpsLedger(tmp_path)
        lp = ledger.create("t", tier=RiskTier.HIGH)
        ledger.transition(lp, Stage.BUILD, "start")
        ledger.transition(lp, Stage.REVIEW, "review")
        ledger.approve(lp, "review", "lead")
        ledger.transition(lp, Stage.BUILD, "rework")
        assert not lp.has_approval("review")

    def test_agent_channel_cannot_sign_off_high_risk(self, tmp_path: Path):
        eng = DevOpsEngine(tmp_path, DevOpsConfig())
        lp = eng.new_loop("auth change", files=["auth.py"], tier=RiskTier.HIGH)
        with pytest.raises(LedgerError, match="HIGH risk"):
            eng.approve(lp, "release", "agent", channel="mcp")
        assert eng.approve(lp, "release", "human", channel="cli").code == 0


class TestMetricsAndCanary:
    def test_dry_run_releases_are_not_dora_deployments(self):
        lp = LoopRecord(id="L20260101-001", title="t", created_at=0.0, updated_at=10.0)
        lp.history = [{"to": Stage.RELEASE.value, "at": 1.0}, {"to": Stage.OBSERVE.value, "at": 2.0}]
        lp.evidence["release"] = {"status": "promoted", "dry_run": True}
        dora = compute_devops_metrics([lp])["dora"]
        assert dora["deploys_per_week"] is None and dora["dry_run_releases"] == 1

    @pytest.mark.parametrize("bad", [{"error_rate": "nan"}, {"error_rate": -0.1}, {"p95_ms": "inf"}])
    def test_non_finite_health_samples_are_rejected(self, bad):
        sample = {"requests": 5000, "error_rate": 0.001, "p95_ms": 10.0, **bad}
        with pytest.raises(ValueError):
            HealthSample.from_dict(sample)

    def test_canary_observes_the_whole_soak_window(self):
        from neoagent.devops.config import ReleasePolicyConfig
        from neoagent.devops.release import ReleaseHooks, ReleaseState, run_progressive_release

        cfg = ReleasePolicyConfig(stages=[(50, 30), (100, 30)])
        samples = iter(
            [HealthSample(5000, 0.001, 50.0), HealthSample(5000, 0.5, 50.0), HealthSample(5000, 0.001, 50.0)]
        )
        sleeps: list[float] = []
        hooks = ReleaseHooks(
            deploy=lambda v, p: None,
            rollback=lambda v: None,
            fetch_health=lambda v, p: next(samples),
            fetch_baseline=lambda: None,
            sleep=sleeps.append,
        )
        state = run_progressive_release(cfg, ReleaseState("v1"), hooks)
        assert state.status == "rolled_back"


# ── Diff parsing & attribution ───────────────────────────────────────────────


class TestDiffParsing:
    def test_deleting_a_test_file_is_flagged_as_test_weakening(self):
        diff = (
            "diff --git a/tests/test_core.py b/tests/test_core.py\n"
            "deleted file mode 100644\n"
            "--- a/tests/test_core.py\n"
            "+++ /dev/null\n"
            "@@ -1,4 +0,0 @@\n"
            "-def test_a():\n"
            "-    assert f(1) == 2\n"
            "-def test_b():\n"
            "-    assert f(2) == 3\n"
        )
        assert {dl.file for dl in parse_diff(diff)} == {"tests/test_core.py"}
        rules = {f.rule for f in StaticASTReviewer().review(diff)}
        assert "test-weakening" in rules

    def test_removed_sql_comment_does_not_become_a_file_header(self):
        diff = mk_diff("db/schema.sql", "-- old note\nSELECT 1;\n", "SELECT 1;\n")
        assert {dl.file for dl in parse_diff(diff)} == {"db/schema.sql"}
        inv = parse_diff(invert_diff(diff))
        assert {dl.file for dl in inv} == {"db/schema.sql"}

    def test_safe_yaml_loader_is_not_flagged(self):
        safe = mk_diff("a.py", "", "data = yaml.load(fh, Loader=yaml.SafeLoader)\n")
        unsafe = mk_diff("a.py", "", "data = yaml.load(fh)\n")
        assert not any(f.rule == "unsafe-deserialization" for f in StaticASTReviewer().review(safe))
        assert any(f.rule == "unsafe-deserialization" for f in StaticASTReviewer().review(unsafe))

    def test_unchanged_defect_in_a_renamed_file_is_carried_over(self, tmp_path: Path):
        old = "import hashlib\nh = hashlib.md5(data)  # legacy checksum\n"
        new = "import hashlib\nh = hashlib.md5(data)  # legacy checksum (moved)\n"
        diff = mk_diff("old.py", old, new, new_path="new.py")
        out = ReviewProtocol(DevOpsConfig().review, tmp_path).run(
            LoopRecord(id="L-test", title="t"), diff, [SecurityReviewer()], 1
        )
        assert out.stats()["introduced"] == 0
        assert out.stats()["fixed_by_change"] == 0


class TestPrivacyScan:
    def test_markup_on_the_line_does_not_hide_a_real_path(self):
        # Assembled at runtime so the repository's own privacy gate never sees a literal path.
        real_path = "C:" + "\\".join(["", "Users", "alice", "proj"])
        line = f'BASE = "{real_path}"  # <b>for example</b>'
        assert scan_line_privacy(line, "a.py", 1, PrivacyPolicyConfig())

    def test_placeholder_user_paths_stay_exempt(self):
        assert not scan_line_privacy("cd /Users/me/project", "README.md", 1, PrivacyPolicyConfig())

    def test_invalid_custom_regex_fails_closed(self):
        with pytest.raises(ValueError, match="blocked_regexes"):
            scan_line_privacy("x", "a.py", 1, PrivacyPolicyConfig(blocked_regexes=["("]))


class TestVcs:
    def test_untracked_source_files_are_reviewed(self, tmp_path: Path):
        from neoagent.devops.vcs import changed_files, diff_against

        _init_repo(tmp_path)
        (tmp_path / "client.py").write_text('API_KEY = "sk-live-0123456789"\n', encoding="utf-8")
        (tmp_path / "devops.toml").write_text("[project]\n", encoding="utf-8")
        diff = diff_against(tmp_path, "main")
        assert "client.py" in changed_files(tmp_path, "main")
        assert "devops.toml" not in changed_files(tmp_path, "main")
        assert any(f.rule == "secret-hardcoded" for f in StaticASTReviewer().review(diff))

    def test_missing_base_falls_back_to_master_then_raises(self, tmp_path: Path):
        from neoagent.devops.vcs import VcsError, diff_against

        _init_repo(tmp_path, branch="master")
        assert diff_against(tmp_path, "main") == ""
        _git(tmp_path, "branch", "-m", "trunk")
        with pytest.raises(VcsError, match="not found"):
            diff_against(tmp_path, "main")


# ── Blueprint & standards stack ──────────────────────────────────────────────


class TestBlueprintAndStandards:
    def test_crud_detection_is_linear_on_adversarial_input(self):
        from neoagent.devops.blueprint.gates import _CRUD_SEQUENCES, _GWT_SEQUENCES, _in_order

        t0 = time.monotonic()
        _in_order("create read update " * 3000, _CRUD_SEQUENCES)
        _in_order("given when " * 3000, _GWT_SEQUENCES)
        assert time.monotonic() - t0 < 1.0

    def test_bare_digits_do_not_quantify_a_vague_criterion(self):
        from neoagent.devops.blueprint.gates import _NUMERIC_THRESHOLD_RE

        assert not _NUMERIC_THRESHOLD_RE.search("Given 2 accounts, When listed, Then results return quickly")
        assert _NUMERIC_THRESHOLD_RE.search("Then p95 latency < 200ms")

    def test_clean_code_check_accepts_markdown_labels(self):
        check = parse_clean_code_check("- `simplicity`: direct\n- **reliability**: guarded\n")
        assert check.simplicity == "direct" and check.reliability == "guarded"

    def test_implementer_reply_uses_the_last_status_line(self):
        from neoagent.devops.blueprint.executor import _parse_implementer_reply
        from neoagent.devops.blueprint.models import ImplementerStatus

        reply = "Template: STATUS: DONE | NEEDS_CONTEXT | BLOCKED\n...\nSTATUS: BLOCKED\n"
        out = _parse_implementer_reply(
            task_id="T1", red_text="", green_text=reply, loaded_layers=[], red_session_id="r", green_session_id="g"
        )
        assert out.status == ImplementerStatus.BLOCKED

    @staticmethod
    def _cc_rules(src: str) -> set[str]:
        return {f.rule for f in CleanCodeReviewer().review(mk_diff("svc/m.py", "", src))}

    def test_cleanup_loop_in_finally_is_not_a_jump(self):
        src = "def f(hs):\n    try:\n        pass\n    finally:\n        for h in hs:\n            if h is None:\n                continue\n"
        assert "py-finally-jump" not in self._cc_rules(src)
        assert "py-finally-jump" in self._cc_rules("def f():\n    try:\n        pass\n    finally:\n        return 1\n")

    def test_immediately_used_lambda_is_not_a_late_binding_closure(self):
        ok = "def f(rows, items):\n    for col in rows:\n        max(items, key=lambda it: it[col])\n"
        bad = "def f(n):\n    fns = []\n    for i in range(n):\n        fns.append(lambda: i)\n    return fns\n"
        assert "py-late-binding-closure" not in self._cc_rules(ok)
        assert "py-late-binding-closure" in self._cc_rules(bad)

    def test_declarative_class_defaults_are_not_shared_mutable_state(self):
        src = "class Item(BaseModel):\n    tags: list[str] = []\n\nclass Meta:\n    fields = ['a']\n"
        assert "py-mutable-class-attr" not in self._cc_rules(src)

    def test_body_growth_past_the_budget_is_attributed_to_the_change(self, tmp_path: Path):
        head = "def run(x):\n"
        old_body = "".join(f"    x += {i}\n" for i in range(10)) + "    return x\n"
        new_body = "".join(f"    x += {i}\n" for i in range(100)) + "    return x\n"
        (tmp_path / "svc").mkdir()
        (tmp_path / "svc" / "m.py").write_text(head + new_body, encoding="utf-8")
        diff = mk_diff("svc/m.py", head + old_body, head + new_body)
        rules = {f.rule for f in CleanCodeReviewer().review(diff, repo_root=tmp_path)}
        assert "cc-long-function" in rules

    def test_old_side_attribution_reads_the_pre_change_file(self, tmp_path: Path):
        old = "def tiny():\n    return 1\n"
        new = "def tiny():\n" + "".join(f"    v{i} = {i}\n" for i in range(95)) + "    return 1\n"
        (tmp_path / "svc").mkdir()
        (tmp_path / "svc" / "m.py").write_text(new, encoding="utf-8")
        diff = mk_diff("svc/m.py", old, new)
        out = ReviewProtocol(DevOpsConfig().review, tmp_path).run(
            LoopRecord(id="L-test", title="t"), diff, [CleanCodeReviewer()], 1
        )
        long_fn = [f for f in out.findings if f.rule == "cc-long-function"]
        assert long_fn and long_fn[0].attribution == "introduced"


class TestBugPatternChecklist:
    CHECKLIST = Path(__file__).resolve().parent.parent / ".bug-patterns" / "checklist.md"

    def test_repository_checklist_is_machine_readable(self):
        from neoagent.devops.reviewers import BugPatternReviewer

        patterns = BugPatternReviewer._parse_checklist(self.CHECKLIST.read_text(encoding="utf-8"))
        assert len(patterns) >= 9

    def test_patterns_apply_to_code_but_not_to_documentation(self, tmp_path: Path):
        from neoagent.devops.reviewers import BugPatternReviewer

        (tmp_path / ".bug-patterns").mkdir()
        (tmp_path / ".bug-patterns" / "checklist.md").write_text(
            self.CHECKLIST.read_text(encoding="utf-8"), encoding="utf-8"
        )
        line = 'cmd = body.get("cmd")\n'
        rev = BugPatternReviewer()
        assert any(f.rule == "bug-pattern:P1" for f in rev.review(mk_diff("svc/a.py", "", line), tmp_path))
        assert rev.review(mk_diff("docs/notes.md", "", line), tmp_path) == []


# ── MCP / skills ─────────────────────────────────────────────────────────────


class TestMcpProtocol:
    @pytest.fixture()
    def server(self, tmp_path: Path):
        from neoagent.mcp.server import MCPDevOpsServer
        from neoagent.skills.registry import SkillRegistry

        return MCPDevOpsServer(workspace_root=tmp_path, skill_registry=SkillRegistry(roots=[]))

    @pytest.mark.parametrize("req", [[], 5, {"jsonrpc": "2.0", "id": 1, "method": 7}])
    def test_malformed_requests_get_an_error_not_a_crash(self, server, req):
        assert server.handle_request(req)["error"]["code"] == -32600

    def test_notifications_get_no_reply(self, server):
        assert server.handle_request({"jsonrpc": "2.0", "method": "ping"}) is None

    def test_missing_tool_argument_is_a_tool_error(self, server):
        res = server.handle_request(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "devops_build", "arguments": {}}}
        )
        assert res["result"]["isError"] is True and "loop_id" in res["result"]["content"][0]["text"]


class TestSkillFrontmatter:
    def test_stdlib_fallback_matches_yaml_on_common_shapes(self, monkeypatch):
        from neoagent.skills.registry import parse_frontmatter

        monkeypatch.setitem(sys.modules, "yaml", None)
        raw = (
            "\ufeff---\n"
            "name: my-skill  # owner team\n"
            "description: >\n  Folded multi\n  line text\n"
            "metadata:\n  triggers: a, b\n"
            "version: null\n"
            "---\nbody\n"
        )
        fm, body = parse_frontmatter(raw)
        assert fm["name"] == "my-skill"
        assert fm["description"] == "Folded multi line text"
        assert fm["metadata"] == {"triggers": "a, b"}
        assert fm["version"] is None
        assert body == "body\n"


# ── Core agent runtime ───────────────────────────────────────────────────────


class TestCoreRuntime:
    @pytest.mark.parametrize("expr", ["9**9**9", "'a'*10**9", "[0]*10**9"])
    def test_calculator_rejects_resource_exhausting_expressions(self, expr):
        from neoagent.core.security import SafeEvaluator

        t0 = time.monotonic()
        with pytest.raises(ValueError):
            SafeEvaluator().evaluate(expr)
        assert time.monotonic() - t0 < 1.0

    def test_dotfiles_keep_their_leading_dot(self, tmp_path: Path, monkeypatch):
        from neoagent.core.tools import fileops

        monkeypatch.setattr(fileops, "get_config", lambda: type("C", (), {"office_dir": tmp_path})())
        assert fileops._resolve_safe(".env") == (tmp_path / ".env").resolve()

    def test_image_tool_is_confined_to_the_workspace(self, tmp_path: Path, monkeypatch):
        from neoagent.core.tools import fileops, vision

        ws = tmp_path / "ws"
        ws.mkdir()
        (tmp_path / "secret.png").write_bytes(b"\x89PNG")
        monkeypatch.setattr(fileops, "get_config", lambda: type("C", (), {"office_dir": ws})())
        with pytest.raises(PermissionError):
            vision._encode_image("../secret.png")

    @pytest.mark.parametrize("host", ["127.0.0.1", "169.254.169.254", "10.0.0.1", "::1"])
    def test_web_fetch_blocks_non_public_addresses(self, host, monkeypatch):
        from neoagent.core.tools import browser

        monkeypatch.delenv(browser.ALLOW_PRIVATE_ENV, raising=False)
        with pytest.raises(ValueError, match="non-public"):
            browser._assert_public_host(host)

    def test_router_classifies_only_the_latest_user_message(self):
        from neoagent.core._compat import HumanMessage, SystemMessage
        from neoagent.core.provider import SmartRouter, TaskComplexity

        router = SmartRouter()
        sys_msg = SystemMessage(content="Think step by step before you implement anything.")
        assert router.classify([sys_msg, HumanMessage(content="hello")]) == TaskComplexity.SIMPLE
        assert router.classify([HumanMessage(content="prove this theorem")]) != TaskComplexity.SIMPLE

    def test_notification_text_never_enters_the_powershell_script(self, monkeypatch):
        from neoagent.core import notify

        calls: list[dict[str, object]] = []
        monkeypatch.setattr(notify.subprocess, "Popen", lambda argv, **kw: calls.append({"argv": argv, **kw}))
        payload = "$(New-Item pwned)"
        assert notify._windows_powershell_toast("t", payload)
        script = Path(calls[0]["argv"][-1]).read_text(encoding="utf-8")
        Path(calls[0]["argv"][-1]).unlink(missing_ok=True)
        assert payload not in script
        assert calls[0]["env"][notify._TOAST_MESSAGE_ENV] == payload

    def test_macos_notification_passes_text_as_argv(self, monkeypatch):
        from neoagent.core import notify

        calls: list[list[str]] = []
        monkeypatch.setattr(notify.subprocess, "Popen", lambda argv, **kw: calls.append(argv))
        notify._macos_notify("t", 'x" & (do shell script "id") & "')
        assert all("do shell script" not in a for a in calls[0][: len(notify._MACOS_NOTIFY_ARGV)])

    def test_sandbox_refuses_host_execution_without_docker(self, monkeypatch):
        import asyncio

        from neoagent.core.tools import executor

        monkeypatch.setattr(executor.DockerSandbox, "is_available", staticmethod(lambda: False))
        assert "refusing" in asyncio.run(executor._host_execution_refusal("docker"))
        assert asyncio.run(executor._host_execution_refusal("process")) is None


class TestServerExposure:
    def test_api_defaults_to_loopback_without_cors(self, monkeypatch):
        from neoagent.core.config import ServerConfig

        for var in ("SERVER_HOST", "SERVER_CORS_ORIGINS"):
            monkeypatch.delenv(var, raising=False)
        cfg = ServerConfig()
        assert cfg.host == "127.0.0.1" and cfg.cors_origins == ""

    def test_api_key_and_loopback_helpers(self):
        pytest.importorskip("fastapi")
        pytest.importorskip("apscheduler")
        from neoagent.server.app import _api_key_ok, _is_loopback

        assert _api_key_ok("Bearer s3cret", "s3cret") and not _api_key_ok("Bearer nope", "s3cret")
        assert _is_loopback("127.0.0.1") and _is_loopback("::1") and not _is_loopback("0.0.0.0")
