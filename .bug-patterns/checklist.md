# Repository Bug Pattern Checklist

Root-cause categories distilled from the full-repository code review (2026-12). Each entry
was confirmed against real code before being fixed; the regex is applied by
`BugPatternReviewer` to every added, non-test line of a reviewed diff. Categories are grouped
by root cause, not by module. New root causes are appended automatically (Harness L7).

### [P1] Command string taken from a request body
- Severity: critical
- Regex: `body\.get\(\s*["'](?:cmd|command|script|shell)["']`
- Message: Never execute a command taken from an HTTP/MCP request body; read commands from repository configuration or the CLI and run them as an argv list without a shell (CWE-78).

| Aspect | Detail |
|---|---|
| **Bug** | Studio `acceptance` action ran `body["cmd"]` through `shell=True`; with no Origin check any web page could trigger it |
| **Detection** | Request field named `cmd` / `command` flowing into `subprocess` |
| **Fix** | Drop the field from the HTTP surface; CLI-only commands via `split_command` + `run_bounded` |
| **Search terms** | `body.get("cmd")`, `shell=True`, `acceptance_cmd` |

### [P2] Subprocess timeout that does not bound wall-clock time
- Severity: minor
- Regex: `subprocess\.run\([^#\n]*timeout\s*=`
- Message: subprocess.run(timeout=...) only kills the direct child; grandchildren keep the pipes open (hangs on Windows). Use neoagent.devops.proc.run_bounded, which kills the process tree.

| Aspect | Detail |
|---|---|
| **Bug** | Pipeline / release / blueprint commands could block a Studio worker forever after the timeout fired |
| **Detection** | `subprocess.run(..., timeout=...)` around user-configured or test commands |
| **Fix** | `run_bounded(argv, cwd=..., timeout=...)` (own process group, tree kill, output spooled to files) |
| **Search terms** | `TimeoutExpired`, `communicate()`, `proc.kill()` |

### [P3] Non-atomic JSON state write
- Severity: minor
- Regex: `(?<!tmp)\.write_text\(\s*json\.dumps\(`
- Message: State files must be written to a unique temp file and swapped in with os.replace; a crash or a concurrent writer otherwise leaves truncated JSON that later reads as empty state.

| Aspect | Detail |
|---|---|
| **Bug** | `blueprint-state.json` / `review-record.json` rewritten in place; a corrupt file was then read as `{}` and the next save dropped spec/design |
| **Detection** | `path.write_text(json.dumps(...))` on files that are read back as state |
| **Fix** | `tmp = path.with_name(f"{path.name}.{pid}.tmp"); tmp.write_text(...); os.replace(tmp, path)`; raise on corrupt JSON |
| **Search terms** | `write_text(json.dumps`, `except json.JSONDecodeError: return {}` |

### [P4] Identifier validated with match() instead of fullmatch()
- Severity: minor
- Regex: `_[A-Z_]*(?:ID|REF|VERSION)_RE\.match\(`
- Message: re.match with a $ anchor accepts a trailing newline ("L20260101-001\n"); validate identifiers that become paths or argv with fullmatch().

| Aspect | Detail |
|---|---|
| **Bug** | Loop IDs and release versions with a trailing newline passed validation |
| **Detection** | `_LOOP_ID_RE.match(x)` / `_VERSION_RE.match(x)` |
| **Fix** | `_LOOP_ID_RE.fullmatch(x)` with the `^`/`$` anchors removed |
| **Search terms** | `_ID_RE.match`, `_VERSION_RE.match` |

### [P5] Chained greedy wildcards in a regex literal (ReDoS)
- Severity: major
- Regex: `\.\*[^"'\n]{0,40}\.\*[^"'\n]{0,40}\.\*`
- Message: Three or more chained greedy wildcards backtrack polynomially on long input; match the keywords in order with successive linear searches instead.

| Aspect | Detail |
|---|---|
| **Bug** | The CRUD-bundle and Given/When/Then detectors took seconds on a 2 KB requirement taken from an HTTP body |
| **Detection** | Regex literals containing three or more chained greedy wildcards |
| **Fix** | `_in_order(text, sequences)`: one `pattern.search(text, pos)` per keyword |
| **Search terms** | `re.DOTALL`, `_GWT_SIGNAL_RE`, `_CRUD_BUNDLE_RE` |

### [P6] Credential fallback across vendors
- Severity: major
- Regex: `api_key_for\([^)]*\)\s*or\s*\w*\.?api_key_for\(`
- Message: Never fall back to another vendor's API key; it is sent as a Bearer token to the selected vendor's endpoint.

| Aspect | Detail |
|---|---|
| **Bug** | With only `OPENAI_API_KEY` set, the OpenAI secret was sent to the DeepSeek/Groq/DashScope endpoints |
| **Detection** | `key = cfg.api_key_for(provider) or cfg.api_key_for("openai")` |
| **Fix** | Use the provider's own key only; require an explicit `base_url` where no safe default exists |
| **Search terms** | `api_key_for("openai")`, `base_url` |

### [P7] User text interpolated into a script or AppleScript source
- Severity: critical
- Regex: `["']osascript["'][^#\n]*\{|_POWERSHELL[A-Z_]*\.format\(`
- Message: Pass user/LLM text as argv or environment variables to a constant script; interpolating it into PowerShell or AppleScript source allows code execution.

| Aspect | Detail |
|---|---|
| **Bug** | A reminder like `$(iwr ...|iex)` executed inside the PowerShell toast here-string; `do shell script` ran through osascript |
| **Detection** | Script templates filled with `.format(message=...)` / f-strings |
| **Fix** | Constant script + `env={...}` (PowerShell) or `on run argv` (AppleScript) |
| **Search terms** | `here-string`, `osascript -e`, `ExecutionPolicy Bypass` |

### [P8] Shared server state mutated outside a lock
- Severity: minor
- Regex: `\bstate\._\w+\[[^\]]+\]\s*[-+]?=`
- Message: ThreadingHTTPServer runs handlers concurrently; mutate DesktopState only through a locked method.

| Aspect | Detail |
|---|---|
| **Bug** | Per-session token counters were updated from concurrent SSE handlers without a lock |
| **Detection** | `state._private_dict[key] += ...` inside a request handler |
| **Fix** | `state.add_session_tokens(session_id, delta)` guarded by the state lock |
| **Search terms** | `ThreadingHTTPServer`, `_approx_session_tokens` |

### [P9] Revision interpolated into a git command without validation
- Severity: minor
- Regex: `_run_git\([^#\n]*\{base\}`
- Message: A revision taken from a request can be parsed by git as an option (--output=...); resolve it with rev-parse --verify --end-of-options first and terminate options with "--" (CWE-88).

| Aspect | Detail |
|---|---|
| **Bug** | `base="--output=..."` from the Studio API reached `git diff`; an unknown base silently dropped every committed change from review |
| **Detection** | `_run_git(root, "diff", f"{base}...HEAD")` |
| **Fix** | `_resolve_base()` (rev-parse with `--end-of-options`, explicit error) and a trailing `"--"` |
| **Search terms** | `{base}...HEAD`, `rev-parse --verify` |
