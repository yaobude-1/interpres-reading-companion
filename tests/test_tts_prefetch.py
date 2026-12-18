"""回归：查词后后台预合成在线发音；预合成与点击共用一个请求；点得更早也不重复联网。"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from rc.config import Config  # noqa: E402
from rc import tts as tts_mod  # noqa: E402
from rc import tts_edge  # noqa: E402
from tests.tmputil import local_temp  # noqa: E402

fails: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        fails.append(name)


def main() -> int:
    with local_temp(prefix="tts-prefetch-") as tmp:
        data = Path(tmp)
        cache = data / "cache"
        cfg = Config(data)
        cfg.data.setdefault("languages", {})["xx"] = {
            "label": "Test",
            "zh_label": "测试",
            "tts_engine": "edge",
            "tts_voice": "fr-FR-DeniseNeural",
        }
        cfg.data["languages"]["yy"] = {
            "label": "Sys",
            "zh_label": "系统",
            "tts_engine": "system",
            "tts_voice": "",
        }

        calls: list[tuple[str, str]] = []
        real_synth = tts_edge.synthesize

        def fake_synth(text, voice, lang, out_path, cache_file=None):
            calls.append((text, voice))
            time.sleep(0.4)
            Path(out_path).write_bytes(b"ID3" + b"\x00" * 4096)
            return voice

        tts_edge.synthesize = fake_synth
        try:
            tts = tts_mod.TTS(cfg, cache)

            print("\n[预合成]")
            started = tts.prefetch("bonjour", "xx")
            t0 = time.time()
            path = tts._edge_synthesize("bonjour", "fr-FR-DeniseNeural", "xx")
            elapsed = time.time() - t0
            check("启动预合成", started)
            check("只联网一次", len(calls) == 1, str(calls))
            check("点击直接拿到音频", path.exists() and path.stat().st_size > 1024)
            check(
                "点击等预合成而不是另起请求",
                elapsed >= 0.3 and elapsed < 3.0,
                f"{elapsed:.2f}s",
            )

            print("\n[已缓存]")
            calls.clear()
            check("缓存命中时不再预合成", tts.prefetch("bonjour", "xx") is False)
            check("没有新的联网请求", not calls, str(calls))

            print("\n[非 Edge 引擎]")
            check("系统音色不预合成", tts.prefetch("bonjour", "yy") is False)

            print("\n[点击先到、预合成后到]")
            calls.clear()
            worker = threading.Thread(
                target=lambda: tts._edge_synthesize("salut", "fr-FR-DeniseNeural", "xx")
            )
            worker.start()
            time.sleep(0.1)
            tts.prefetch("salut", "xx")
            worker.join()
            check("仍然只联网一次", len(calls) == 1, str(calls))
        finally:
            tts_edge.synthesize = real_synth

        print("\n[查词后触发预合成]")
        real_cfg = Path.home() / ".reading-companion" / "config.json"
        if not real_cfg.exists():
            print("  (没有真实配置，跳过)")
        else:
            (data / "config.json").write_text(real_cfg.read_text(encoding="utf-8"), encoding="utf-8")
            app_cfg = Config(data)
            app_cfg.data["server_port"] = 18926
            app_cfg.data["dict_view_default"] = "simple"
            app_cfg.save()
            from app import Application

            app = Application(app_cfg, enable_hotkeys=False, silent=True)
            try:
                app.open_panel()
                app.root.update()
                hits = app.service.lookup_all("sciences", lang_hint="fr")
                if not hits:
                    print("  (没有法语词条，跳过)")
                else:
                    entry = next(
                        (h["entry"] for h in hits if "Hachette" in (h["entry"].get("source") or "")),
                        hits[0]["entry"],
                    )
                    got: list[tuple] = []
                    app.popup.cb["speak_prefetch"] = lambda *args: got.append(args)
                    app.panel.cb["speak_prefetch"] = lambda *args: got.append(args)
                    app.popup.show_dictionary(entry, (300, 300), "sciences", hits)
                    app.root.update()
                    check(
                        "浮窗显示词条后触发预合成",
                        any(a[0] == "sciences" and a[1] for a in got),
                        str(got),
                    )
                    app.panel._prefetch_dict_audio(entry, "sciences")
                    check(
                        "面板显示词条后触发预合成",
                        len(got) >= 2,
                        str(got),
                    )

                    print("\n[预合成前的筛选]")
                    started: list[tuple] = []
                    app.service.tts.prefetch = lambda text, lang: started.append((text, lang))
                    app.config.data["audio_source"] = "dict_only"
                    app.prefetch_speak("sciences", "fr", "hwd/x.mp3", "d1")
                    time.sleep(0.15)
                    check("只用词典音频时不预合成", not started, str(started))
                    app.config.data["audio_source"] = "dict_first"
                    app.service.dicts.audio_by_id = lambda dict_id, key: b"ID3" + b"\x00" * 16
                    app.prefetch_speak("sciences", "fr", "hwd/x.mp3", "d1")
                    time.sleep(0.15)
                    check("词典有音频时不预合成", not started, str(started))
                    app.service.dicts.audio_by_id = lambda dict_id, key: None
                    app.prefetch_speak("sciences", "fr", "hwd/x.mp3", "d1")
                    time.sleep(0.15)
                    check(
                        "词典没音频时预合成",
                        started == [("sciences", "fr")],
                        str(started),
                    )
                    started.clear()
                    app.config.data["audio_source"] = "tts"
                    app.prefetch_speak("sciences", "fr", "hwd/x.mp3", "d1")
                    time.sleep(0.15)
                    check("只用 TTS 时预合成", started == [("sciences", "fr")], str(started))
            finally:
                app.shutdown()

    print("\n失败项：", fails if fails else "无")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
