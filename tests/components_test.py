"""Derived components sidecar: load/validate/rank (pure helpers)."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python"))
from recall_block import components_path, load_components, rank_components

def test_path_is_sidecar_next_to_library():
    assert components_path(r"C:\x\flymemory_v3.pkl").endswith("flymemory_v3.components.json")

def test_missing_or_bad_sidecar_is_none():
    with tempfile.TemporaryDirectory() as d:
        db = os.path.join(d, "lib.pkl")
        assert load_components(db) is None
        open(components_path(db), "w", encoding="utf-8").write("not json")
        assert load_components(db) is None

def test_load_filters_invalid_and_keeps_links():
    with tempfile.TemporaryDirectory() as d:
        db = os.path.join(d, "lib.pkl")
        payload = {"components": [
            {"text": "port 8765", "evidence_ids": [1, 2], "group": "ops", "kind": "fact"},
            {"text": "", "evidence_ids": [3]},
            "bad",
        ]}
        open(components_path(db), "w", encoding="utf-8").write(json.dumps(payload))
        data = load_components(db)
        assert len(data["components"]) == 1
        c = data["components"][0]
        assert c["evidence_ids"] == [1, 2] and c["group"] == "ops" and c["kind"] == "fact"

def test_rank_uses_similarity_diversity_and_min_sim():
    comps = [
        {"text": "a", "group": "g1", "embedding": [1.0, 0.0]},
        {"text": "b", "group": "g1", "embedding": [0.999, 0.01]},
        {"text": "c", "group": "g2", "embedding": [0.9, 0.435]},
    ]
    ranked = rank_components([1.0, 0.0], comps, top_k=3, min_sim=0.0,
                             redundancy_penalty=0.05, group_penalty=0.1)
    assert [c["text"] for _s, c in ranked] == ["a", "c", "b"], ranked
    only = rank_components([1.0, 0.0], comps, top_k=3, min_sim=0.95)
    assert len(only) == 2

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
