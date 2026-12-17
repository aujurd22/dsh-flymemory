"""diverse_order(): prefer complementary hits over near-duplicate ones."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python"))
from recall_block import diverse_order, group_of

class E:
    def __init__(self, tags):
        self.tags = tags

def test_near_duplicate_is_pushed_down():
    sims = [0.90, 0.89, 0.70]
    embeddings = [[1.0, 0.0], [1.0, 0.01], [0.0, 1.0]]
    order = diverse_order(sims, embeddings, groups=["app:a"] * 3,
                          redundancy_penalty=0.3, group_penalty=0.0)
    assert order == [0, 2, 1], order

def test_group_penalty_prefers_other_group():
    sims = [0.90, 0.85, 0.82]
    order = diverse_order(sims, embeddings=None,
                          groups=["comp:a", "comp:a", "comp:b"],
                          redundancy_penalty=0.0, group_penalty=0.1)
    assert order == [0, 2, 1], order

def test_zero_penalty_is_plain_similarity_order():
    sims = [0.70, 0.95, 0.80]
    assert diverse_order(sims, embeddings=None, groups=["a", "a", "a"],
                         redundancy_penalty=0.0, group_penalty=0.0) == [1, 2, 0]

def test_group_of_prefers_comp_tag():
    assert group_of(E(["app:dsh", "comp:lessons"])) == "comp:lessons"
    assert group_of(E(["app:dsh"])) == "app:dsh"
    assert group_of(E([])) == ""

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
