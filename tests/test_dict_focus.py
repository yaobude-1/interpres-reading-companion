"""回归：点击别处 / 切换页签时，词典搜索框要失焦。"""

from __future__ import annotations

import shutil
import sys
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


def main() -> int:
    data = HERE / ".dictfocus"
    shutil.rmtree(data, ignore_errors=True)
    data.mkdir(parents=True)

    cfg = Config(data)
    cfg.data["dictionaries"] = {}
    cfg.save()

    from app import Application

    app = Application(cfg, enable_hotkeys=False)
    app.open_panel()
    app.root.update()
    app.panel._show_tab("dict")
    app.root.update()
    panel = app.panel

    print("\n[初始焦点]")
    panel.dict_input.focus_force()
    app.root.update()
    check(
        "焦点在搜索框",
        app.root.focus_get() is panel.dict_input,
        str(app.root.focus_get()),
    )

    print("\n[点击页面别处]")
    panel.content.event_generate("<Button-1>", x=6, y=6)
    app.root.update()
    check(
        "点背景后失焦",
        app.root.focus_get() is not panel.dict_input,
        str(app.root.focus_get()),
    )

    print("\n[点回搜索框]")
    panel.dict_input.event_generate("<Button-1>", x=6, y=6)
    app.root.update()
    check(
        "点回后重新获得焦点",
        app.root.focus_get() is panel.dict_input,
        str(app.root.focus_get()),
    )

    print("\n[切换页签]")
    panel.dict_input.focus_force()
    app.root.update()
    panel._show_tab("translate")
    app.root.update()
    check(
        "切页签后失焦",
        app.root.focus_get() is not panel.dict_input,
        str(app.root.focus_get()),
    )

    app.shutdown()
    shutil.rmtree(data, ignore_errors=True)
    print("\n失败项：", fails if fails else "无")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
