"""FlyMemory 2.0 timeline resolvers: current / initial / at_time / history + trust."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python", "flymemory"))
import timeline as tl


class E:
    def __init__(self, mid, key, value, vf, vt, source, sup=None):
        self.memory_id = mid; self.state_key = key; self.state_value = value
        self.valid_from = vf; self.valid_to = vt; self.source = source
        self.superseded_by = sup; self.timestamp = vf; self.text = f"{value} text"
        self.tags = ["app:test"]


def make():
    return [
        E(1, "acct.role", "intern", 100.0, 200.0, "hook", 2),
        E(2, "acct.role", "engineer", 200.0, 300.0, "model", 3),
        E(3, "acct.role", "lead", 300.0, None, "auto"),
        E(4, "acct.role", None, 100.0, 100.0, "model"),
        E(5, "other.key", "x", 150.0, None, "model"),
    ]


def test_current_initial_history():
    t = tl.build_state_timeline(make())
    assert len(t["acct.role"]) == 3
    assert tl.resolve_state(t, "acct.role", "current")["value"] == "lead"
    assert tl.resolve_state(t, "acct.role", "initial")["value"] == "intern"
    h = tl.resolve_state(t, "acct.role", "history")
    assert [r["value"] for r in h] == ["intern", "engineer", "lead"]


def test_at_time_intervals_and_boundaries():
    t = tl.build_state_timeline(make())
    assert tl.resolve_state(t, "acct.role", "at_time", 150)["value"] == "intern"
    assert tl.resolve_state(t, "acct.role", "at_time", 200)["value"] == "engineer"
    assert tl.resolve_state(t, "acct.role", "at_time", 250)["value"] == "engineer"
    assert tl.resolve_state(t, "acct.role", "at_time", 300)["value"] == "lead"
    assert tl.resolve_state(t, "acct.role", "at_time", 50) is None


def test_trust_filter():
    t = tl.build_state_timeline(make())
    # hook=v1 is U, auto=v3 is T, model=v2 is A; min_trust=U keeps only hook
    assert tl.resolve_state(t, "acct.role", "current", min_trust="U")["value"] == "intern"
    assert tl.resolve_state(t, "acct.role", "current", min_trust="T")["value"] == "lead"
    assert len(tl.resolve_state(t, "acct.role", "history", min_trust="T")) == 2
    try:
        tl.resolve_state(t, "acct.role", "current", min_trust="X")
        raise AssertionError("bad trust")
    except ValueError:
        pass


def test_legacy_valid_to_inferred():
    e1 = E(1, "k", "old", 10.0, None, "model", 2)
    e2 = E(2, "k", "new", 20.0, None, "model", None)
    t = tl.build_state_timeline([e1, e2])
    assert t["k"][0]["valid_to"] == 20.0
    assert tl.resolve_state(t, "k", "at_time", 15)["value"] == "old"
    assert tl.resolve_state(t, "k", "at_time", 20)["value"] == "new"


def test_parse_time():
    assert tl.parse_time("2026-01-01") > 1_700_000_000
    assert abs(tl.parse_time("2026-01-01T00:00:00") - tl.parse_time("2026-01-01")) < 2.0
    assert tl.parse_time("") is None
    assert tl.parse_time(123.5) == 123.5


if __name__ == "__main__":
    fail = 0
    for n, f in sorted(globals().items()):
        if n.startswith("test_") and callable(f):
            try: f(); print("  ok  ", n)
            except AssertionError as e: fail += 1; print("  FAIL", n, e)
    print("PASS" if not fail else f"{fail} failure(s)")
    sys.exit(1 if fail else 0)
