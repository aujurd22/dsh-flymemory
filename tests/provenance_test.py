"""Deterministic hard-literal provenance guard for distilled/components memory."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python"))
from dream import literal_provenance_missing

SOURCE = "服务在 127.0.0.1:8765；配置 D:\\app\\config.yml；接口 https://example.com/api；版本 v2.3.1；错误 HTTP 502；函数 `flymemory_recall_block`。"
LEGIT = "服务保持 127.0.0.1:8765，配置 D:\\app\\config.yml，接口 https://example.com/api，版本 v2.3.1。"

def test_legit_literals_pass():
    assert literal_provenance_missing(LEGIT, [SOURCE]) == []

def test_tool_and_url_fabrications_caught():
    text = "服务改成 127.0.0.1:9999，配置 /etc/passwd，接口 https://evil.example/x，版本 v9.9.9，HTTP 404，函数 `rm_rf`。"
    missing = literal_provenance_missing(text, [SOURCE])
    joined = "|".join(missing)
    for needle in ("port:9999", "path:/etc/passwd", "url:https://evil.example/x", "version:v9.9.9", "error:HTTP 404", "code:rm_rf"):
        assert needle in joined, (needle, joined)

def test_plain_dates_and_counts_not_flagged():
    # dates / small counts are deliberately outside the hard-literal guard
    assert literal_provenance_missing("2026-12-23 有 3 项", [SOURCE]) == []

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
