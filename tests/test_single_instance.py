"""回归：老实例正在退出时，新启动应等它释放互斥体，而不是误弹“已经在后台运行”。"""

from __future__ import annotations

import shutil
import sys
import threading
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from rc.config import Config  # noqa: E402

fails: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        fails.append(name)


class FakeK32:
    """只模拟 GetLastError 的 183（互斥体已存在）与 0（已释放）。"""

    def __init__(self) -> None:
        self.state = 183
        self.creates = 0

    def CreateMutexW(self, *args) -> int:  # noqa: N802
        self.creates += 1
        return 12345

    def GetLastError(self) -> int:  # noqa: N802
        return self.state

    def CloseHandle(self, handle) -> None:  # noqa: N802
        return None


def main() -> int:
    data = HERE / ".singleinst"
    shutil.rmtree(data, ignore_errors=True)
    data.mkdir(parents=True)
    cfg = Config(data)
    cfg.data["server_port"] = 18864
    cfg.save()

    import ctypes

    import app as app_module

    warned: list[int] = []
    app_module._warn_already_running = lambda: warned.append(1)
    app_module._focus_existing_window = lambda: False
    app_module._show_panel_of_running = lambda _c: False
    app_module._show_settings_of_running = lambda _c: False

    fake = FakeK32()
    ctypes.windll = types.SimpleNamespace(kernel32=fake)

    print("\n[老实例 0.6 秒后退出]")

    def release() -> None:
        time.sleep(0.6)
        fake.state = 0

    thread = threading.Thread(target=release)
    thread.start()
    start = time.time()
    ok = app_module._single_instance(cfg)
    elapsed = time.time() - start
    thread.join()
    check("等到锁释放后启动", ok, str(ok))
    check("没有弹提示", not warned, str(warned))
    check("确实等待过", 0.4 <= elapsed < 2.0, f"{elapsed:.2f}s")

    print("\n[老实例一直不退]")
    handle = app_module._MUTEX_HANDLE
    if handle:
        fake.CloseHandle(handle)
        app_module._MUTEX_HANDLE = None
    warned.clear()
    fake.state = 183
    start = time.time()
    ok = app_module._single_instance(cfg)
    elapsed = time.time() - start
    check("超时后不启动", not ok, str(ok))
    check("弹一次提示", len(warned) == 1, str(warned))
    check("等待约 2.5 秒", elapsed >= 2.0, f"{elapsed:.2f}s")

    shutil.rmtree(data, ignore_errors=True)
    print("\n失败项：", fails if fails else "无")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
