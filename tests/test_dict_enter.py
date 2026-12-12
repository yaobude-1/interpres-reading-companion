"""回归：没有建议列表时按回车也能直接查词（不必去点「查」）。"""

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


class Key:
    def __init__(self, sym: str) -> None:
        self.keysym = sym


def main() -> int:
    data = HERE / ".dictenter"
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

    calls: list[dict] = []
    panel._lookup_dict = lambda **kwargs: calls.append(kwargs)

    print("\n[没有建议列表]")
    panel.dict_input.delete(0, "end")
    panel.dict_input.insert(0, "court")
    panel._hide_suggestions()
    app.root.update()
    result = panel._on_suggest_key(Key("Return"))
    app.root.update()
    check("回车直接查词", len(calls) == 1, str(calls))
    check("按记录模式查词", bool(calls and calls[0].get("record") is True), str(calls))
    check("回车返回 break", result == "break", str(result))

    print("\n[有建议但未选中]")
    calls.clear()
    panel._render_suggestions(
        [
            {"word": "court", "pos": "n", "gloss": ""},
            {"word": "courir", "pos": "v", "gloss": ""},
        ]
    )
    panel._suggest_index = -1
    app.root.update()
    panel._on_suggest_key(Key("Return"))
    app.root.update()
    check("回车查当前输入", len(calls) == 1, str(calls))

    print("\n[文本没变时不重排建议]")
    panel.dict_input.delete(0, "end")
    panel.dict_input.insert(0, "court")
    panel._on_dict_typing()
    check("输入变化会排建议", panel._dict_job is not None, str(panel._dict_job))
    if panel._dict_job is not None:
        panel.win.after_cancel(panel._dict_job)
    panel._dict_job = None
    panel._on_dict_typing()  # 回车 KeyRelease：文本没变
    check("文本没变不重排", panel._dict_job is None, str(panel._dict_job))
    panel.dict_input.insert("end", "s")
    panel._on_dict_typing()
    check("文本变化会重排", panel._dict_job is not None, str(panel._dict_job))
    if panel._dict_job is not None:
        panel.win.after_cancel(panel._dict_job)
        panel._dict_job = None

    app.shutdown()
    shutil.rmtree(data, ignore_errors=True)
    print("\n失败项：", fails if fails else "无")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
