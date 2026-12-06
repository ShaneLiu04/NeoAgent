"""Regression tests for memory pruning bugs."""

from neoagent.core._compat import AIMessage, HumanMessage, SystemMessage
from neoagent.core.memory import ShortTermMemory


class TestShortTermMemoryRegression:
    def test_prune_keeps_latest_turn_even_when_it_exceeds_limits(self):
        """The in-flight turn is never dropped: it holds the question being answered."""
        mem = ShortTermMemory(max_turns=1, max_tokens=10)
        msgs = [
            SystemMessage(content="sys"),
            HumanMessage(content="Question 1"),
            AIMessage(content="Answer 1 with a very long text that exceeds token limit easily"),
            HumanMessage(content="Question 2"),
            AIMessage(content="Answer 2 also very long and definitely over the token limit"),
        ]
        kept, discarded = mem.prune(msgs)
        assert any(isinstance(m, SystemMessage) for m in kept)
        non_system_kept = [m for m in kept if not isinstance(m, SystemMessage)]
        assert [m.content for m in non_system_kept][0] == "Question 2"
        assert len(non_system_kept) == 2
        assert [m.content for m in discarded] == [
            "Question 1",
            "Answer 1 with a very long text that exceeds token limit easily",
        ]

    def test_prune_keeps_only_recent_turns(self):
        mem = ShortTermMemory(max_turns=2, max_tokens=100_000)
        msgs = []
        for i in range(6):
            msgs.append(HumanMessage(content=f"Q{i}"))
            msgs.append(AIMessage(content=f"A{i}"))
        kept, discarded = mem.prune(msgs)
        # 6 turns total, keep last 2 -> discard first 4 turns (8 messages)
        assert len(discarded) == 8
        assert len(kept) == 4  # system msgs (0) + last 2 turns (4 msgs)
