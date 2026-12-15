"""merge_certificate(): a merge may not drop concrete facts."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python"))
from dream import merge_certificate

def test_keeps_numbers_dates_urls():
    a = "服务端口 8765，用法见 https://example.com/a，2026-10-31 上线"
    b = "端口是 8765；文档 https://example.com/a；上线日期 2026-10-31"
    merged = "服务端口 8765，文档 https://example.com/a，2026-10-31 上线"
    ok, why = merge_certificate([a, b], merged)
    assert ok, why

def test_missing_number_rejected():
    ok, why = merge_certificate(["端口 8765", "端口也是 8765"], "端口 8080")
    assert not ok and "8765" in why

def test_missing_url_rejected():
    ok, why = merge_certificate(
        ["见 https://example.com/x", "同上 https://example.com/x"],
        "见某链接")
    assert not ok and "url" in why

def test_missing_filesystem_path_rejected():
    ok, why = merge_certificate(
        ["配置在 D:\\djr82\\app", "配置 D:\\djr82\\app"],
        "配置在本地")
    assert not ok and "path" in why

def test_long_verbose_merge_rejected():
    a = "端口 8765"
    b = "端口 8765"
    merged = "端口 8765 " + ("非常详细的说明" * 20)
    ok, why = merge_certificate([a, b], merged)
    assert not ok and "too long" in why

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
