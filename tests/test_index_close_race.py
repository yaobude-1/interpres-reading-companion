"""回归：索引关闭与并发查询撞车时不能崩（曾导致 sqlite3.dll 0xc0000005）。"""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from rc.mdx_index import MdxIndex  # noqa: E402
from tmputil import local_temp  # noqa: E402

fails: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        fails.append(name)


def main() -> int:
    with local_temp("index-race-") as tmp:
        os.environ["INTERPRES_INDEX_DIR"] = str(Path(tmp) / "indexes")
        path = Path(tmp) / "dict.mdx"
        path.write_bytes(b"x" * 32)
        keys = [(f"word{i:04d}", i * 10) for i in range(500)]
        index = MdxIndex.open_or_build(path, lambda: iter(keys), lambda key: key)
        check("built index", index is not None)
        assert index is not None

        errors: list[str] = []
        stop = threading.Event()

        def reader() -> None:
            while not stop.is_set():
                try:
                    index.find_folded("word0250")
                    index.prefix("word02", 5)
                except Exception as exc:  # noqa: BLE001 - 任何异常都记录
                    errors.append(repr(exc))
                    return

        threads = [threading.Thread(target=reader, daemon=True) for _ in range(4)]
        for thread in threads:
            thread.start()
        time.sleep(0.05)

        # 关键点：查询线程还在跑的时候直接 close（旧实现会在这里崩进程）
        index.close()
        time.sleep(0.05)
        stop.set()
        for thread in threads:
            thread.join(timeout=2)

        check("并发 close 未崩溃", True)
        check("查询未抛异常", not errors, str(errors[:3]))
        check("关闭后查询返回 None", index.find_exact("word0001") is None)
        check("关闭后前缀返回空", index.prefix("word", 5) == [])
        index.close()  # 重复 close 安全
        check("重复 close 安全", True)

    print("\n失败项：", fails if fails else "无")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
