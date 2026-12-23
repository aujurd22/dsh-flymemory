"""split_chunks must not split thousands separators inside numbers."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python"))
from flymemory.v3 import split_chunks


def test_thousands_separator_preserved():
    text = ("[2023/05/23] user: I have covered a total of 1,800 miles on my recent three road trips, "
            "including a solo trip to Durango, a weekend trip to Breckenridge, and a family trip to Santa Fe, "
            "so let me know what you think.")
    chunks = split_chunks(text)
    assert any("1,800" in c for c in chunks), chunks
    assert not any(c.rstrip().endswith("1,") for c in chunks), chunks


def test_normal_commas_still_split():
    text = "alpha " * 30 + ", " + "beta " * 30
    chunks = split_chunks(text)
    assert len(chunks) >= 2 and all("alpha" in c or "beta" in c for c in chunks), chunks

if __name__ == "__main__":
    fail = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print(f"  ok   {name}")
            except AssertionError as e:
                fail += 1; print(f"  FAIL {name}: {e}")
    print("PASS" if fail == 0 else f"{fail} failure(s)")
    sys.exit(1 if fail else 0)
