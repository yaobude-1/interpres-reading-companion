"""回归：原版 WebView2 未就绪时不能只留一块空白；超时要回退精简。"""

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


class StubHost:
    instances: list["StubHost"] = []

    def __init__(self, frame, **kwargs) -> None:
        self.frame = frame
        self.error = ""
        self.active = False
        self._ready_cb = None
        self.shown = False
        StubHost.instances.append(self)

    def ensure(self) -> bool:
        return True

    def load_url(self, url: str) -> bool:
        return True

    def ensure_async(self, callback) -> None:
        self._ready_cb = callback

    def finish(self, ok: bool) -> None:
        if self._ready_cb is not None:
            self._ready_cb(ok)

    def show(self) -> None:
        self.shown = True

    def hide(self) -> None:
        self.shown = False

    def resize(self) -> None:
        pass

    def pause(self, seconds: float = 0.25) -> None:
        pass

    def dispose(self) -> None:
        pass

    def execute_script_async(self, *args, **kwargs) -> None:
        pass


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
    with local_temp(prefix="orig-gate-") as tmp:
        data = Path(tmp)
        (data / "config.json").write_text(real.read_text(encoding="utf-8"), encoding="utf-8")
        cfg = Config(data)
        cfg.data["server_port"] = 18913
        cfg.data["dict_view_default"] = "original"
        cfg.save()

        import rc.webview_host as webview_host

        webview_host.WebViewHost = StubHost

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
            app.popup.show_dictionary(entry, (300, 300), "sciences", hits)
            pump(app, 0.6)
            host = StubHost.instances[-1]

            print("\n[未就绪]")
            check("先不显示 WebView", not host.shown, str(host.shown))
            label = getattr(app.popup, "_dict_loading", None)
            check("显示加载提示", bool(label and label.winfo_exists()), "")

            print("\n[就绪]")
            host.active = True
            host.finish(True)
            pump(app, 0.3)
            check("就绪后显示页面", host.shown, str(host.shown))
            check(
                "加载提示消失",
                not (label is not None and label.winfo_exists() and label.winfo_ismapped()),
                "",
            )

            print("\n[超时]")
            host.active = False
            host.shown = False
            host._ready_cb = None
            app.popup._set_dict_view_mode("original")
            pump(app, 6.4)
            check("超时回退精简", app.popup._dict_view_mode == "simple", app.popup._dict_view_mode)
            notice = getattr(app.popup, "_dict_view_notice", None)
            text = notice.cget("text") if notice is not None else ""
            check("提示超时", "超时" in text, text)
        finally:
            app.shutdown()

    print("\n失败项：", fails if fails else "无")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
