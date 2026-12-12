"""界面缩放：逻辑像素 / 几何字符串的换算与边界。"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from rc import theme  # noqa: E402

fails: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        fails.append(name)


def main() -> int:
    print("\n[2x 缩放]")
    theme.set_ui_scale(2.0)
    check("px 翻倍", theme.px(10) == 20, str(theme.px(10)))
    check(
        "geometry 只放大宽高",
        theme.geometry("640x880+5+6") == "1280x1760+5+6",
        theme.geometry("640x880+5+6"),
    )
    check("纯位置不变", theme.geometry("+10+20") == "+10+20", theme.geometry("+10+20"))
    check(
        "logical 还原宽高",
        theme.logical_geometry("1280x1760+5+6") == "640x880+5+6",
        theme.logical_geometry("1280x1760+5+6"),
    )

    print("\n[1x 不变]")
    theme.set_ui_scale(1.0)
    check("px 不变", theme.px(10) == 10, str(theme.px(10)))
    check("geometry 不变", theme.geometry("640x880") == "640x880", theme.geometry("640x880"))

    print("\n[边界]")
    theme.set_ui_scale(10)
    check("上限 3x", theme.UI_SCALE == 3.0, str(theme.UI_SCALE))
    theme.set_ui_scale("x")
    check("非法值回 1x", theme.UI_SCALE == 1.0, str(theme.UI_SCALE))
    theme.set_ui_scale(0.1)
    check("下限 0.75x", theme.UI_SCALE == 0.75, str(theme.UI_SCALE))

    print("\n[最小尺寸不超过屏幕]")
    class FakeWin:
        def __init__(self, width: int, height: int) -> None:
            self._width = width
            self._height = height

        def winfo_screenwidth(self) -> int:
            return self._width

        def winfo_screenheight(self) -> int:
            return self._height

    theme.set_ui_scale(1.5)
    check(
        "1920x1080 下最小高度不被顶死",
        theme.min_size(FakeWin(1920, 1080), 520, 700) == (780, 702),
        str(theme.min_size(FakeWin(1920, 1080), 520, 700)),
    )
    theme.set_ui_scale(2.0)
    check(
        "3840x2160 下按 2x 放大",
        theme.min_size(FakeWin(3840, 2160), 520, 700) == (1040, 1400),
        str(theme.min_size(FakeWin(3840, 2160), 520, 700)),
    )
    theme.set_ui_scale(1.0)
    check(
        "屏幕信息取不到时按普通缩放",
        theme.min_size(object(), 520, 700) == (520, 700),
        str(theme.min_size(object(), 520, 700)),
    )

    print("\n失败项：", fails if fails else "无")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
