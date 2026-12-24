"""Candidate quarantine append-only store."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python", "flymemory"))
from candidates import CandidateStore


def test_candidate_lifecycle():
    with tempfile.TemporaryDirectory() as d:
        st = CandidateStore(os.path.join(d, "cand.jsonl"))
        a = st.add("maybe fact A", tags=["app:dsh"], state_key="k", reason="low confidence")
        b = st.add("maybe fact B")
        assert a["id"].startswith("cand-") and a["status"] == "candidate"
        assert len(st.list()) == 2
        assert st.close(a["id"], "dropped", "not true")
        assert len(st.list()) == 1 and len(st.list(include_closed=True)) == 2
        assert st.get(a["id"])["status"] == "dropped"
        assert not st.close("missing", "dropped")
        # corrupt line should be skipped, not crash
        with open(st.path, "a", encoding="utf-8") as fh:
            fh.write("not-json\n")
        assert len(st.list(include_closed=True)) == 2
        assert st.close(b["id"], "promoted", "verified", memory_id=99)
        got = st.get(b["id"])
        assert got["status"] == "promoted" and got["memory_id"] == 99


if __name__ == "__main__":
    fail = 0
    for n, f in sorted(globals().items()):
        if n.startswith("test_") and callable(f):
            try: f(); print("  ok  ", n)
            except AssertionError as e: fail += 1; print("  FAIL", n, e)
    print("PASS" if not fail else f"{fail} failure(s)")
    sys.exit(1 if fail else 0)
