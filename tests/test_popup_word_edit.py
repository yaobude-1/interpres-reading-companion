"""回归：浮窗词头编辑框退出后能再次聚焦；Esc/Enter 只收起编辑，不关闭弹窗。"""

from __future__ import annotations

import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from tests.tmputil import local_temp  # noqa: E402

from rc.config import Config  # noqa: E402

fails: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        fails.append(name)


def pump(app, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.root.update()
        time.sleep(0.02)


def main() -> int:
    real = Path.home() / ".reading-companion" / "config.json"
    if not real.exists():
        print("没有真实配置，跳过")
        return 0
    with local_temp(prefix="popup-word-edit-") as tmp:
        data = Path(tmp)
        (data / "config.json").write_text(real.read_text(encoding="utf-8"), encoding="utf-8")
        cfg = Config(data)
        cfg.data["server_port"] = 18925
        cfg.data["dict_view_default"] = "simple"
        cfg.save()

        from app import Application

        app = Application(cfg, enable_hotkeys=False, silent=True)
        try:
            app.open_panel()
            app.root.update()
            hits = app.service.lookup_all("sciences", lang_hint="fr")
            if not hits:
                print("没有法语词条，跳过")
                return 0
            entry = next(
                (h["entry"] for h in hits if "Hachette" in (h["entry"].get("source") or "")),
                hits[0]["entry"],
            )
            popup = app.popup
            popup.show_dictionary(entry, (300, 300), "sciences", hits)
            pump(app, 0.4)
            label = popup._dict_word_label

            def click_edit(tag: str) -> None:
                label.event_generate("<Button-1>")
                pump(app, 0.4)
                box = getattr(popup, "_dict_entry", None)
                check(f"{tag} 出现编辑框", box is not None)
                if box is not None:
                    try:
                        focused = popup.win.focus_get()
                    except Exception:
                        focused = None
                    check(f"{tag} 编辑框拿到焦点", focused is box, f"focus={focused}")

            click_edit("第一次")

            box = getattr(popup, "_dict_entry", None)
            if box is not None:
                box.event_generate("<Escape>")
                pump(app, 0.3)
            check("Esc 收起编辑框", getattr(popup, "_dict_entry", None) is None)
            check("Esc 不关闭弹窗", popup.win.state() == "normal", popup.win.state())

            click_edit("第二次")

            box = getattr(popup, "_dict_entry", None)
            if box is not None:
                box.event_generate("<Return>")
                pump(app, 0.3)
            check("Enter 收起编辑框", getattr(popup, "_dict_entry", None) is None)
            check("Enter 不关闭弹窗", popup.win.state() == "normal", popup.win.state())
        finally:
            app.shutdown()

    print("\n失败项：", fails if fails else "无")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
