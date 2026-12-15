"""lineage(): walk superseded_by backwards, oldest first, including self."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python"))
from flymemory.v3 import MemoryEntry, SmartMemory

def add(mem, mid, ts=None, superseded_by=None):
    mem.memories.append(MemoryEntry(
        text=f"entry {mid}", response="", embedding=None,
        timestamp=ts if ts is not None else float(mid),
        last_accessed=0.0, access_count=0, tags=["app:test"],
        memory_id=mid, source="import", superseded_by=superseded_by))

def test_chain_is_oldest_first_and_includes_self():
    mem = SmartMemory(n_bits=512, decay_tau=2592000.0)
    add(mem, 1, 10); add(mem, 2, 20); add(mem, 3, 30)
    mem.supersede(1, 2)
    mem.supersede(2, 3)
    ids = [m.memory_id for m in mem.lineage(3)]
    assert ids == [1, 2, 3], ids

def test_active_entry_without_history_returns_self_only():
    mem = SmartMemory(n_bits=512, decay_tau=2592000.0)
    add(mem, 5)
    assert [m.memory_id for m in mem.lineage(5)] == [5]

def test_missing_id_returns_empty():
    mem = SmartMemory(n_bits=512, decay_tau=2592000.0)
    assert mem.lineage(999) == []

def test_bounded_depth_and_entries():
    mem = SmartMemory(n_bits=512, decay_tau=2592000.0)
    for i in range(1, 8):
        add(mem, i, i * 10)
    for i in range(1, 7):
        mem.supersede(i, i + 1)
    chain = mem.lineage(7, max_depth=2, max_entries=4)
    assert [m.memory_id for m in chain] == [5, 6, 7], [m.memory_id for m in chain]

if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print(f"  ok   {name}")
            except AssertionError as e:
                failures += 1; print(f"  FAIL {name}: {e}")
    print("PASS" if failures == 0 else f"{failures} failure(s)")
    sys.exit(1 if failures else 0)
