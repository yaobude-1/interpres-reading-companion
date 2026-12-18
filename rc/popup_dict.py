"""Popup: dictionary entry view (senses, morphology, similar words)."""

from __future__ import annotations

import logging
import json
import queue
import threading
import tkinter as tk

from .dict_view_controller import view_url
from .popup_common import source_label
from .theme import (
    ACCENT,
    BG,
    DIM,
    FONT_FAMILY,
    GREEN,
    MUTED,
    PANEL,
    PANEL_ALT,
    TEXT,
)

log = logging.getLogger("rc")

_POPUP_SENSE_LIMIT = 50


class DictViewMixin:
    def _dict_action(self, parent, text: str, command) -> tk.Label:
        label = tk.Label(
            parent,
            text=text,
            bg=PANEL,
            fg=TEXT,
            font=(FONT_FAMILY, 9),
            padx=10,
            pady=5,
            cursor="hand2",
        )
        label.bind("<Button-1>", lambda _e: command())
        label.bind("<Enter>", lambda _e: label.configure(bg=PANEL_ALT))
        label.bind("<Leave>", lambda _e: label.configure(bg=PANEL))
        return label

    def show_dictionary(self, entry: dict, anchor, word: str = "", alternatives=None) -> None:
        """本地词典查词结果（不花 token）；有变位/变格时提供「时态」页签。"""
        self._reset_to_translate(chat_button=False)
        self._mode = "dict"
        self._dict = entry
        self._dict_entry = entry
        if not hasattr(self, "_dict_view_mode"):
            self._dict_view_mode = str(self.config.get("dict_view_default", "simple"))
        if anchor != self._anchor:
            self._user_moved = False
        self._anchor = anchor
        self._dict_word = word or entry.get("word") or entry.get("query") or ""
        self.current = None
        self._clear(keep_web=True)
        self._dict_tabs = None
        self._dict_editing = False
        self._dict_entry = None
        self.title.configure(text="查词")

        head = tk.Frame(self.body, bg=BG)
        head.pack(fill="x", pady=(2, 6))
        self._dict_word_label = self._label(
            head, self._dict_word, fg=TEXT, font=(FONT_FAMILY, 17, "bold")
        )
        self._dict_word_label.pack(side="left")
        self._dict_word_label.configure(cursor="hand2")
        self._dict_word_label.bind("<Button-1>", lambda _e: self._edit_dict_word())
        self._dict_word_label.bind(
            "<Enter>",
            lambda _e: self._dict_word_label.configure(
                font=(FONT_FAMILY, 17, "bold", "underline")
            ),
        )
        self._dict_word_label.bind(
            "<Leave>",
            lambda _e: self._dict_word_label.configure(font=(FONT_FAMILY, 17, "bold")),
        )
        edit = self._label(head, "✎", fg=DIM, font=(FONT_FAMILY, 11))
        edit.pack(side="left", padx=(8, 0))
        edit.configure(cursor="hand2")
        edit.bind("<Button-1>", lambda _e: self._edit_dict_word())
        edit.bind("<Enter>", lambda _e: edit.configure(fg=ACCENT))
        edit.bind("<Leave>", lambda _e: edit.configure(fg=DIM))
        phonetic = (entry.get("phonetic") or "").strip()
        if phonetic:
            self._label(head, f"/{phonetic}/", fg=MUTED, font=(FONT_FAMILY, 9)).pack(
                side="left", padx=(8, 0)
            )
        if entry.get("audio_key") or entry.get("lang") or self._lang:
            speak = self._label(head, "🔊", fg=ACCENT, font=(FONT_FAMILY, 12))
            speak.pack(side="left", padx=(8, 0))
            speak.configure(cursor="hand2")
            speak.bind("<Button-1>", lambda _e: self._speak())
            speak.bind("<Enter>", lambda _e: speak.configure(fg=TEXT))
            speak.bind("<Leave>", lambda _e: speak.configure(fg=ACCENT))
        finder = self.cb.get("find_word")
        saved = finder(entry.get("lang") or self._lang or "", self._dict_word) if finder else None
        star = self._label(
            head, "★" if saved else "☆",
            fg="#f5c542" if saved else ACCENT, font=(FONT_FAMILY, 13),
        )
        star.pack(side="left", padx=(8, 0))
        star.configure(cursor="hand2")
        star.bind("<Button-1>", lambda _e, st=star: self._save_dict_word(st))
        star.bind("<Enter>", lambda _e: star.configure(fg=TEXT))
        star.bind("<Leave>", lambda _e, st=star: st.configure(fg=st.cget("fg")))
        source = entry.get("source") or ""
        if source:
            self._label(head, source_label(source), fg=GREEN, font=(FONT_FAMILY, 8)).pack(
                side="left", padx=(8, 0)
            )
        simple = tk.Frame(self.body, bg=BG)
        self._dict_simple = simple
        redirect = (entry.get("redirect") or "").strip()
        if redirect:
            self._show_redirect_notice(redirect, entry, parent=simple)

        self._dict_view_bar = tk.Frame(self.body, bg=BG)
        self._dict_view_bar.pack(fill="x", pady=(0, 6))
        self._label(self._dict_view_bar, "视图", fg=DIM, font=(FONT_FAMILY, 8)).pack(
            side="left", padx=(0, 6)
        )
        self._dict_view_buttons = {}
        for key, text in (("simple", "精简"), ("original", "原版")):
            button = self._label(
                self._dict_view_bar,
                text,
                fg=TEXT if key == "simple" else DIM,
                font=(FONT_FAMILY, 8),
                bg=PANEL if key == "simple" else BG,
                padx=7,
                pady=2,
            )
            button.pack(side="left", padx=(0, 4))
            button.configure(cursor="hand2")
            button.bind("<Button-1>", lambda _e, k=key: self._set_dict_view_mode(k))
            self._dict_view_buttons[key] = button
        self._dict_view_notice = self._label(
            self._dict_view_bar, "", fg=MUTED, font=(FONT_FAMILY, 8)
        )
        self._dict_view_notice.pack(side="right")

        alternatives = alternatives or []
        if len(alternatives) > 1:
            bar = tk.Frame(self.body, bg=BG)
            bar.pack(fill="x", pady=(0, 6))
            current_id = (entry.get("dict_id") or "").strip()
            current = (entry.get("source") or "", entry.get("lang") or "")
            for hit in alternatives:
                hit_id = (hit.get("dict_id") or "").strip()
                active = (
                    hit_id == current_id
                    if current_id
                    else (hit.get("source") or "", hit.get("lang") or "") == current
                )
                label = tk.Label(
                    bar,
                    text=source_label(hit.get("source", "")),
                    bg=PANEL if active else BG,
                    fg=TEXT if active else DIM,
                    font=(FONT_FAMILY, 8),
                    padx=8,
                    pady=3,
                    cursor="hand2",
                )
                label.pack(side="left", padx=(0, 6))
                label.bind(
                    "<Button-1>",
                    lambda _e, h=hit: self.show_dictionary(
                        h["entry"], self._anchor, self._dict_word, alternatives
                    ),
                )

        morph = entry.get("morph") or {}
        if morph:
            # 原形条放在视图切换之下、内容之上：原版视图也能看到、能点。
            morph_bar = tk.Frame(self.body, bg=BG)
            morph_bar.pack(fill="x", pady=(0, 4))
            lemma_text = morph.get("lemma") or ""
            lemma_label = self._label(
                morph_bar,
                f"原形 {lemma_text}（{morph.get('label', '')}）",
                fg=ACCENT,
                font=(FONT_FAMILY, 9),
            )
            lemma_label.pack(fill="x", pady=(0, 6))
            if lemma_text:
                lemma_label.configure(cursor="hand2")
                lemma_label.bind("<Button-1>", lambda _e, w=lemma_text: self._dict_jump(w))
            tabs = tk.Frame(morph_bar, bg=BG)
            tabs.pack(fill="x", pady=(0, 4))
            self._dict_tabs = tabs
            self._dict_tab_meaning = tk.Label(
                tabs, text="释义", bg=PANEL, fg=TEXT, font=(FONT_FAMILY, 9, "bold"),
                padx=12, pady=4, cursor="hand2",
            )
            self._dict_tab_meaning.pack(side="left")
            has_cases = any((t or {}).get("cases") for t in (morph.get("tables") or []))
            self._dict_tab_conj = tk.Label(
                tabs, text="变格" if has_cases else "时态", bg=BG, fg=DIM, font=(FONT_FAMILY, 9, "bold"),
                padx=12, pady=4, cursor="hand2",
            )
            self._dict_tab_conj.pack(side="left", padx=(6, 0))
            self._dict_tab_meaning.bind("<Button-1>", lambda _e: self._show_dict_tab("meaning"))
            self._dict_tab_conj.bind("<Button-1>", lambda _e: self._show_dict_tab("conj"))

        container = tk.Frame(simple, bg=BG)
        container.pack(fill="x", pady=(4, 0))
        self._dict_meaning = tk.Frame(container, bg=BG)
        self._dict_meaning.pack(fill="x")
        self._dict_conj = tk.Frame(container, bg=BG)
        # 义项控件按需构建：默认「原版」视图下不建这几百个 Tk 控件。
        self._dict_simple_built = False

        actions = tk.Frame(simple, bg=BG)
        actions.pack(fill="x", pady=(10, 4))
        self._dict_action(actions, "用 AI 译", self._translate_dict_word).pack(side="right")

        self.footer.configure(text="Enter 收藏 · 空格 发音 · Esc 关闭")
        self._apply_dict_view_mode()
        self._reveal()
        self._prefetch_dict_audio()

    def _prefetch_dict_audio(self) -> None:
        """词条出现时预合成在线发音，点 🔊 时直接用缓存。"""
        prefetch = self.cb.get("speak_prefetch")
        if prefetch is None:
            return
        entry = self._dict or {}
        text = (self._dict_word or "").strip()
        lang = str(entry.get("lang") or self._lang or "").strip()
        if not text or not lang:
            return
        try:
            prefetch(text, lang, entry.get("audio_key") or "", entry.get("dict_id") or "")
        except Exception as exc:  # noqa: BLE001 - 预合成失败不影响查词
            log.debug("浮窗预合成发音失败: %s", exc)

    def _show_dict_tab(self, name: str) -> None:
        if not hasattr(self, "_dict_tab_conj") or not hasattr(self, "_dict_conj"):
            return
        if getattr(self, "_dict_view_mode", "simple") == "original":
            # 原版视图下点「释义 / 时态」：切回精简视图，表格才有地方显示
            self._set_dict_view_mode("simple")
        if name == "conj":
            self._dict_meaning.pack_forget()
            self._dict_conj.pack(fill="x")
        else:
            self._dict_conj.pack_forget()
            self._dict_meaning.pack(fill="x")
        self._style_dict_tabs(name)

    def _style_dict_tabs(self, active: str = "") -> None:
        for tab_name, tab in (
            ("meaning", getattr(self, "_dict_tab_meaning", None)),
            ("conj", getattr(self, "_dict_tab_conj", None)),
        ):
            if tab is None:
                continue
            try:
                tab.configure(
                    bg=PANEL if tab_name == active else BG,
                    fg=TEXT if tab_name == active else DIM,
                )
            except tk.TclError:  # 控件可能已销毁，刻意忽略
                pass

    # ------------------------------------------------------------ inline original
    def _set_dict_view_mode(self, mode: str) -> None:
        if mode not in ("simple", "original"):
            return
        self._dict_view_mode = mode
        self._update_dict_view_buttons()
        self._apply_dict_view_mode()

    def _update_dict_view_buttons(self) -> None:
        for key, button in getattr(self, "_dict_view_buttons", {}).items():
            active = key == getattr(self, "_dict_view_mode", "simple")
            button.configure(bg=PANEL if active else BG, fg=TEXT if active else DIM)

    def _apply_dict_view_mode(self) -> None:
        if getattr(self, "_dict_simple", None) is None:
            return
        if getattr(self, "_dict_view_mode", "simple") == "original":
            self._show_inline_original()
        else:
            self._show_inline_simple()

    def _show_inline_simple(self) -> None:
        self._original_gen = getattr(self, "_original_gen", 0) + 1
        self._cancel_original_watchdog()
        loading = getattr(self, "_dict_loading", None)
        if loading is not None:
            try:
                loading.place_forget()
            except tk.TclError:
                pass
        host = getattr(self, "_dict_inline_host", None)
        if host is not None:
            host.hide()
        frame = getattr(self, "_dict_inline_frame", None)
        if frame is not None:
            try:
                frame.pack_forget()
            except tk.TclError:
                pass
        simple = getattr(self, "_dict_simple", None)
        if simple is not None:
            try:
                simple.pack(fill="x")
            except tk.TclError:
                pass
            self._build_dict_simple_content()
        tabs = getattr(self, "_dict_tabs", None)
        if tabs is not None:
            try:
                tabs.pack(fill="x", pady=(0, 4))
            except tk.TclError:  # 控件可能已销毁，刻意忽略
                pass
        self._style_dict_tabs("meaning")
        self._restore_outer_scrollbar()
        self._update_dict_view_buttons()
        try:
            self.win.update_idletasks()
            self._place()
        except tk.TclError:
            pass

    def _build_dict_simple_content(self) -> None:
        """首次切到「精简」时才构建义项控件（大词条会有数百个 Tk 控件）。"""
        if getattr(self, "_dict_simple_built", False):
            return
        self._dict_simple_built = True
        self._dict_sense_limit = _POPUP_SENSE_LIMIT
        entry = getattr(self, "_dict", None) or {}
        self._render_dict_senses(self._dict_meaning, entry)
        morph = entry.get("morph") or {}
        if morph:
            self._render_morph_tables(self._dict_conj, morph)

    def _show_inline_original(self) -> None:
        entry = self._dict or {}
        query = (self._dict_word or entry.get("query") or entry.get("word") or "").strip()
        dict_id = str(entry.get("dict_id") or "").strip()
        lang = str(entry.get("lang") or self._lang or "en")
        picker = self.cb.get("dict_raw_word")
        if picker is not None:
            raw_word = str(picker(entry, query) or "").strip()
        else:
            raw_word = str(entry.get("matched") or entry.get("word") or query).strip()
        if not raw_word:
            self._inline_fallback("原版里没有这个词条，已回退精简")
            return
        port, token, running = self._dict_server_info()
        if not running or not port:
            self._inline_fallback("原版不可用：本地词典服务未启动")
            return
        frame = self._ensure_inline_frame()
        host = getattr(self, "_dict_inline_host", None)
        if frame is None or host is None:
            self._inline_fallback("原版不可用：WebView2 未初始化")
            return
        if not host.ensure():
            self._inline_fallback(f"原版不可用：{host.error or 'WebView2 初始化失败'}")
            return
        url = view_url(port, token, raw_word, lang=lang, dict_id=dict_id)
        if not host.load_url(url):
            self._inline_fallback(f"原版不可用：{host.error or '加载失败'}")
            return
        simple = getattr(self, "_dict_simple", None)
        if simple is not None:
            try:
                simple.pack_forget()
            except tk.TclError:
                pass
        # 原版视图不需要「释义 / 时态」页签，只保留上面的原形条
        tabs = getattr(self, "_dict_tabs", None)
        if tabs is not None:
            try:
                tabs.pack_forget()
            except tk.TclError:
                pass
        frame.pack(fill="x", pady=(4, 0))
        self._set_original_loading()
        self._use_inline_scrollbar()
        self._style_dict_tabs("")
        self._update_dict_view_buttons()
        if getattr(self, "_dict_view_notice", None) is not None:
            self._dict_view_notice.configure(
                text="" if raw_word == query else f"{query} → {raw_word}"
            )
        try:
            self.win.update_idletasks()
            self._place()
        except tk.TclError:
            pass
        self._original_gen = getattr(self, "_original_gen", 0) + 1
        gen = self._original_gen
        self._cancel_original_watchdog()
        if getattr(host, "active", False):
            # 已经初始化过：直接显示，不用等
            self._show_original_now()
        else:
            try:
                self._original_watchdog = self.win.after(
                    6000, lambda g=gen: self._on_original_timeout(g)
                )
            except tk.TclError:
                self._original_watchdog = None
            try:
                host.ensure_async(lambda ok, g=gen: self._on_original_ready(g, ok))
            except Exception as exc:  # noqa: BLE001 - 就绪回调失败按超时处理
                log.debug("浮窗 WebView 就绪回调失败: %s", exc)
        try:
            self.win.after_idle(self._resize_inline_dict)
        except tk.TclError:
            pass

    def _set_original_loading(self) -> None:
        """就绪前先在原版区域放一句提示，避免只看到一块空白。"""
        frame = getattr(self, "_dict_inline_frame", None)
        if frame is None:
            return
        try:
            label = getattr(self, "_dict_loading", None)
            if label is None or not label.winfo_exists():
                label = tk.Label(
                    frame,
                    text="正在加载原版…",
                    bg=BG,
                    fg=MUTED,
                    font=(FONT_FAMILY, 9),
                )
                self._dict_loading = label
            label.place(relx=0.5, rely=0.5, anchor="center")
        except tk.TclError:
            pass

    def _cancel_original_watchdog(self) -> None:
        job = getattr(self, "_original_watchdog", None)
        if job is not None:
            try:
                self.win.after_cancel(job)
            except tk.TclError:
                pass
        self._original_watchdog = None

    def _show_original_now(self) -> None:
        self._cancel_original_watchdog()
        if getattr(self, "_dict_view_mode", "simple") != "original":
            return
        label = getattr(self, "_dict_loading", None)
        if label is not None:
            try:
                label.place_forget()
            except tk.TclError:
                pass
        host = getattr(self, "_dict_inline_host", None)
        if host is None:
            return
        host.show()
        self._resize_inline_dict()
        host.resize()

    def _on_original_ready(self, gen: int, ok: bool) -> None:
        if gen != getattr(self, "_original_gen", 0):
            return
        if ok:
            self._show_original_now()
            return
        host = getattr(self, "_dict_inline_host", None)
        message = (getattr(host, "error", "") if host is not None else "") or "原版加载失败"
        self._inline_fallback(f"原版不可用，已回退精简：{message}")

    def _on_original_timeout(self, gen: int) -> None:
        if gen != getattr(self, "_original_gen", 0):
            return
        host = getattr(self, "_dict_inline_host", None)
        if host is not None and getattr(host, "active", False):
            self._show_original_now()
            return
        self._inline_fallback("原版加载超时，已回退精简")

    def _inline_fallback(self, message: str) -> None:
        self._cancel_original_watchdog()
        self._dict_view_mode = "simple"
        self._show_inline_simple()
        if getattr(self, "_dict_view_notice", None) is not None:
            self._dict_view_notice.configure(text=message)

    def _resize_inline_dict(self) -> None:
        frame = getattr(self, "_dict_inline_frame", None)
        host = getattr(self, "_dict_inline_host", None)
        if frame is None or host is None or getattr(self, "_dict_view_mode", "simple") != "original":
            return
        try:
            # The inline frame starts below the view/source rows. Using the
            # whole canvas height made the WebView extend under the footer,
            # so its last lines were unreachable even at scroll bottom.
            frame_top = max(0, frame.winfo_rooty() - self.canvas.winfo_rooty())
            available = int(self.canvas.winfo_height()) - frame_top - 8
            if available < 120:
                return
            frame.configure(height=max(200, available))
            host.resize()
        except tk.TclError:
            pass

    def _use_inline_scrollbar(self) -> None:
        try:
            self.scrollbar.pack(side="right", fill="y", padx=(0, 4), pady=(2, 4))
            self.scrollbar.configure(command=self._scroll_inline_original)
            self.canvas.configure(yscrollcommand="")
        except tk.TclError:
            return
        self._inline_scroll_metrics = None
        self._schedule_inline_scroll_sync()

    def _restore_outer_scrollbar(self) -> None:
        job = getattr(self, "_inline_scroll_job", None)
        if job is not None:
            try:
                self.win.after_cancel(job)
            except tk.TclError:
                pass
            self._inline_scroll_job = None
        try:
            self.scrollbar.configure(command=self.canvas.yview)
            self.canvas.configure(yscrollcommand=self.scrollbar.set)
            self.scrollbar.pack(side="right", fill="y", padx=(0, 4), pady=(2, 4))
        except tk.TclError:
            pass

    def _schedule_inline_scroll_sync(self) -> None:
        if getattr(self, "_dict_view_mode", "simple") != "original":
            return
        try:
            self._inline_scroll_job = self.win.after(250, self._sync_inline_scroll)
        except tk.TclError:
            self._inline_scroll_job = None

    def _sync_inline_scroll(self) -> None:
        self._inline_scroll_job = None
        host = getattr(self, "_dict_inline_host", None)
        if host is None or getattr(self, "_dict_view_mode", "simple") != "original":
            return
        host.execute_script_async(
            "JSON.stringify({y:window.scrollY,"
            "h:document.documentElement.scrollHeight,"
            "c:document.documentElement.clientHeight})",
            self._apply_inline_scroll_metrics,
        )
        self._schedule_inline_scroll_sync()

    def _apply_inline_scroll_metrics(self, result) -> None:
        if not result:
            return
        try:
            data = json.loads(result)
            if isinstance(data, str):
                data = json.loads(data)
            y = float(data.get("y") or 0)
            height = float(data.get("h") or 0)
            client = float(data.get("c") or 0)
        except (ValueError, TypeError):
            return
        self._inline_scroll_metrics = (y, height, client)
        if height <= client:
            self.scrollbar.set(0, 1)
            return
        self.scrollbar.set(y / height, min(1.0, (y + client) / height))

    def _scroll_inline_original(self, *args) -> None:
        if len(args) < 2:
            return
        metrics = getattr(self, "_inline_scroll_metrics", None)
        if not metrics:
            return
        y, height, client = metrics
        maximum = max(1.0, height - client)
        if args[0] == "moveto":
            try:
                target = float(args[1]) * maximum
            except ValueError:
                return
        elif args[0] == "scroll":
            try:
                number = float(args[1])
            except ValueError:
                return
            step = client * 0.9 if str(args[2]) == "pages" else 40
            target = y + number * step
        else:
            return
        target = max(0.0, min(maximum, target))
        host = getattr(self, "_dict_inline_host", None)
        if host is not None:
            host.execute_script_async(f"window.scrollTo(0, {target})", lambda _r: None)

    def _ensure_inline_frame(self):
        frame = getattr(self, "_dict_inline_frame", None)
        if frame is not None:
            try:
                if frame.winfo_exists():
                    return frame
            except tk.TclError:
                pass
        try:
            from .webview_host import WebViewHost

            frame = tk.Frame(self.body, bg=BG, height=430)
            frame.pack_propagate(False)
            self._dict_inline_frame = frame
            self._dict_inline_host = WebViewHost(frame, on_lookup=self._dict_jump)
            return frame
        except Exception as exc:  # noqa: BLE001 - 原版不可用回退精简
            log.debug("浮窗 WebView 创建失败: %s", exc)
            return None

    def _dict_server_info(self) -> tuple[int, str, bool]:
        getter = self.cb.get("dict_server")
        if not callable(getter):
            return 0, "", False
        try:
            port, token, running = getter()
            return int(port or 0), str(token or ""), bool(running)
        except Exception:
            return 0, "", False

    def _dispose_inline_dict(self) -> None:
        self._cancel_original_watchdog()
        self._dict_loading = None
        self._restore_outer_scrollbar()
        host = getattr(self, "_dict_inline_host", None)
        if host is not None:
            try:
                host.dispose()
            except Exception as exc:  # noqa: BLE001 - 关闭时 WebView 失败不影响弹窗
                log.debug("浮窗 WebView 关闭失败: %s", exc)
            self._dict_inline_host = None
        frame = getattr(self, "_dict_inline_frame", None)
        if frame is not None:
            try:
                frame.destroy()
            except tk.TclError:
                pass
            self._dict_inline_frame = None
        self._dict_simple = None

    def _show_redirect_notice(self, target: str, entry: dict, parent=None) -> None:
        """词典把查询词重定向到了另一个词条：明确提示，别冒充。"""
        source = source_label(entry.get("source") or "")
        box = tk.Frame(parent or self.body, bg=PANEL_ALT)
        box.pack(fill="x", pady=(0, 8))
        self._label(
            box,
            f"{source or '词典'} 把「{self._dict_word}」重定向到「{target}」，"
            f"下面是 {target} 的词条。",
            fg=MUTED,
            font=(FONT_FAMILY, 8),
            bg=PANEL_ALT,
        ).pack(fill="x", padx=10, pady=(6, 2))
        row = tk.Frame(box, bg=PANEL_ALT)
        row.pack(fill="x", padx=10, pady=(0, 6))
        view = self._label(
            row, f"查看 {target}", fg=ACCENT, font=(FONT_FAMILY, 8), bg=PANEL_ALT
        )
        view.pack(side="left")
        view.configure(cursor="hand2")
        view.bind("<Button-1>", lambda _e: self._dict_jump(target))
        ai = self._label(
            row, "用 AI 译这个词", fg=ACCENT, font=(FONT_FAMILY, 8), bg=PANEL_ALT
        )
        ai.pack(side="left", padx=(10, 0))
        ai.configure(cursor="hand2")
        ai.bind("<Button-1>", lambda _e: self._translate_dict_word())

    def _render_dict_senses(self, parent, entry: dict) -> None:
        matched = entry.get("matched") or ""
        user_form = (entry.get("user_form") or "").strip()
        if user_form:
            user_row = tk.Frame(parent, bg=BG)
            user_row.pack(fill="x", pady=(0, 6))
            self._label(
                user_row,
                f"用户词形：{user_form} → {matched or entry.get('word') or ''}",
                fg=ACCENT,
                font=(FONT_FAMILY, 8),
            ).pack(side="left")
        if (
            matched
            and matched.lower() != self._dict_word.lower()
            and not entry.get("morph")
            and not user_form
        ):
            accent = entry.get("match") == "accent"
            hint_row = tk.Frame(parent, bg=BG)
            hint_row.pack(fill="x", pady=(0, 6))
            self._label(
                hint_row, "重音匹配到 " if accent else "按原形 ", fg=DIM, font=(FONT_FAMILY, 8)
            ).pack(side="left")
            lemma_link = self._label(
                hint_row, matched, fg=ACCENT, font=(FONT_FAMILY, 8, "underline")
            )
            lemma_link.pack(side="left")
            lemma_link.configure(cursor="hand2")
            lemma_link.bind("<Button-1>", lambda _e, w=matched: self._dict_jump(w))
            if not accent:
                self._label(
                    hint_row, " 查到", fg=DIM, font=(FONT_FAMILY, 8)
                ).pack(side="left")
        all_senses = entry.get("senses") or []
        limit = max(1, int(getattr(self, "_dict_sense_limit", _POPUP_SENSE_LIMIT)))
        senses = all_senses[:limit]
        groups: dict[str, list[dict]] = {}
        order: list[str] = []
        for sense in senses:
            pos = (sense.get("pos") or "").strip()
            if pos not in groups:
                groups[pos] = []
                order.append(pos)
            groups[pos].append(sense)
        suggestions = entry.get("lemma_suggestions") or []
        if suggestions:
            hint = tk.Frame(parent, bg=BG)
            hint.pack(fill="x", pady=(2, 4))
            self._label(hint, "您是否要查找：", fg=MUTED, font=(FONT_FAMILY, 9)).pack(side="left")
            for idx, cand in enumerate(suggestions):
                if idx:
                    self._label(hint, " / ", fg=MUTED, font=(FONT_FAMILY, 9)).pack(side="left")
                link = self._label(
                    hint, cand, fg=ACCENT, font=(FONT_FAMILY, 9, "underline")
                )
                link.pack(side="left")
                link.configure(cursor="hand2")
                link.bind("<Button-1>", lambda _e, w=cand: self._dict_jump(w))
        for pos in order:
            if pos:
                self._label(
                    parent, pos, fg=ACCENT, font=(FONT_FAMILY, 9, "bold")
                ).pack(fill="x", pady=(6, 2))
            for index, sense in enumerate(groups[pos], start=1):
                row = tk.Frame(parent, bg=BG)
                row.pack(fill="x", pady=(0, 2))
                self._label(
                    row, f"{index}.", fg=ACCENT, font=(FONT_FAMILY, 9)
                ).pack(side="left", anchor="n", padx=(0, 4))
                definition = sense.get("definition_cn") or sense.get("definition") or ""
                self._label(
                    row, definition, fg=TEXT, font=(FONT_FAMILY, 10),
                    wraplength=self.width - 110,
                ).pack(side="left", anchor="w")
                example = (sense.get("example") or "").strip()
                if example:
                    self._label(
                        parent, example, fg=MUTED, font=(FONT_FAMILY, 9),
                        wraplength=self.width - 80,
                    ).pack(fill="x", padx=(26, 0), pady=(0, 2))
                example_cn = (sense.get("example_cn") or "").strip()
                if example_cn:
                    self._label(
                        parent, example_cn, fg=DIM, font=(FONT_FAMILY, 9),
                        wraplength=self.width - 80,
                    ).pack(fill="x", padx=(26, 0), pady=(0, 2))
        if len(all_senses) > len(senses):
            more = self._label(
                parent,
                f"…还有 {len(all_senses) - len(senses)} 条义项，点击显示全部",
                fg=ACCENT, font=(FONT_FAMILY, 9),
            )
            more.pack(fill="x", pady=(4, 0))
            more.configure(cursor="hand2")
            more.bind("<Button-1>", lambda _e: self._dict_expand_senses(parent, entry))
        if not (entry.get("senses") or []):
            self._label(
                parent, "（词典里这个词没有释义）", fg=MUTED, font=(FONT_FAMILY, 9)
            ).pack(fill="x", pady=(0, 6))

    def _dict_expand_senses(self, parent, entry: dict) -> None:
        self._dict_sense_limit = 10**9
        for child in list(parent.winfo_children()):
            child.destroy()
        self._render_dict_senses(parent, entry)

    def _render_morph_tables(self, parent, morph: dict) -> None:
        target = (morph.get("form") or "").lower()
        tables = morph.get("tables") or []
        # 含查询形式的时态组排到最前面
        def has_target(group) -> bool:
            for row in group.get("rows") or []:
                if isinstance(row, dict):
                    if target and target in (
                        (row.get("sing") or "").lower(),
                        (row.get("plur") or "").lower(),
                    ):
                        return True
                elif isinstance(row, (tuple, list)) and len(row) == 2:
                    if (row[1] or "").lower() == target:
                        return True
            return False
        tables = sorted(tables, key=lambda g: 0 if has_target(g) else 1)
        for group in tables:
            card = tk.Frame(parent, bg=PANEL)
            card.pack(fill="x", pady=(0, 8))
            header = tk.Frame(card, bg=PANEL_ALT)
            header.pack(fill="x")
            self._label(
                header,
                f"{group.get('zh', '')}  {group.get('fr', '')}",
                fg=ACCENT,
                font=(FONT_FAMILY, 9, "bold"),
                bg=PANEL_ALT,
            ).pack(anchor="w", padx=10, pady=(6, 4))
            body = tk.Frame(card, bg=PANEL)
            body.pack(fill="x", padx=10, pady=(4, 8))
            if group.get("cases"):
                for row in group.get("rows") or []:
                    line = tk.Frame(body, bg=PANEL)
                    line.pack(fill="x")
                    self._label(
                        line, row.get("case", ""), fg=DIM, font=(FONT_FAMILY, 9), bg=PANEL
                    ).pack(side="left", pady=1)
                    for key, _fallback in (("sing", ""), ("plur", "")):
                        value = (row.get(key) or "").strip()
                        if not value:
                            continue
                        mine = value.lower() == target
                        value_label = self._label(
                            line,
                            value,
                            fg=ACCENT if mine else TEXT,
                            font=(FONT_FAMILY, 10, "bold" if mine else "normal"),
                            bg=PANEL,
                        )
                        value_label.pack(side="left", padx=(14, 0), pady=1)
                        value_label.configure(cursor="hand2")
                        value_label.bind(
                            "<Button-1>", lambda _e, w=value: self._dict_jump(w)
                        )
            else:
                for person, form in group.get("rows") or []:
                    line = tk.Frame(body, bg=PANEL)
                    line.pack(fill="x")
                    self._label(
                        line, person, fg=DIM, font=(FONT_FAMILY, 9), bg=PANEL
                    ).pack(side="left", pady=1)
                    mine = (form or "").lower() == target
                    form_label = self._label(
                        line,
                        form,
                        fg=ACCENT if mine else TEXT,
                        font=(FONT_FAMILY, 10, "bold" if mine else "normal"),
                        bg=PANEL,
                    )
                    form_label.pack(side="left", padx=(14, 0), pady=1)
                    if form and " " not in form.strip():
                        form_label.configure(cursor="hand2")
                        form_label.bind(
                            "<Button-1>", lambda _e, w=form: self._dict_jump(w)
                        )

    def show_saved_word(self, row: dict, anchor) -> None:
        """生词本里双击的词：本地词典查不到时，用保存下来的信息拼一张卡片。"""
        self._reset_to_translate(chat_button=False)
        self._mode = "dict"
        self._dict = None
        self._dict_word = (row.get("word") or row.get("lemma") or "").strip()
        self._lang = row.get("lang") or self._lang or "en"
        if anchor != self._anchor:
            self._user_moved = False
        self._anchor = anchor
        self.current = None
        self._clear()
        self._dict_editing = False
        self._dict_entry = None
        self.title.configure(text="生词")

        head = tk.Frame(self.body, bg=BG)
        head.pack(fill="x", pady=(2, 4))
        self._label(
            head, self._dict_word, fg=TEXT, font=(FONT_FAMILY, 17, "bold")
        ).pack(side="left")
        reading = (row.get("reading") or "").strip()
        if reading:
            if not reading.startswith("/"):
                reading = f"/{reading}/"
            self._label(head, reading, fg=MUTED, font=(FONT_FAMILY, 9)).pack(
                side="left", padx=(8, 0)
            )
        speak = self._label(head, "🔊", fg=ACCENT, font=(FONT_FAMILY, 12))
        speak.pack(side="left", padx=(8, 0))
        speak.configure(cursor="hand2")
        speak.bind("<Button-1>", lambda _e: self._speak())
        self._label(head, "★", fg="#f5c542", font=(FONT_FAMILY, 13)).pack(
            side="left", padx=(8, 0)
        )

        meta = [str(v) for v in (row.get("pos"), row.get("book"), row.get("lang")) if v]
        if meta:
            self._label(
                self.body, " · ".join(meta), fg=DIM, font=(FONT_FAMILY, 8)
            ).pack(fill="x")

        meaning = (row.get("meaning") or row.get("dict_meaning") or "").strip()
        if meaning:
            self._label(self.body, meaning, fg=TEXT, font=(FONT_FAMILY, 10)).pack(
                fill="x", pady=(6, 4)
            )

        sentence = (row.get("sentence") or "").strip()
        example = (row.get("dict_example") or "").strip()
        if sentence or example:
            self._label(self.body, "例句", fg=MUTED, font=(FONT_FAMILY, 8)).pack(
                fill="x", pady=(4, 0)
            )
            if sentence:
                self._label(self.body, sentence, fg=TEXT, font=(FONT_FAMILY, 9)).pack(fill="x")
            if example and example != sentence:
                self._label(self.body, example, fg=MUTED, font=(FONT_FAMILY, 9)).pack(fill="x")

        source = (row.get("dict_source") or "").strip()
        if source:
            self._label(
                self.body, source_label(source), fg=GREEN, font=(FONT_FAMILY, 8)
            ).pack(fill="x", pady=(4, 0))

        actions = tk.Frame(self.body, bg=BG)
        actions.pack(fill="x", pady=(8, 4))
        self._dict_action(actions, "用 AI 译", self._translate_dict_word).pack(side="left")
        if meaning:
            self._dict_action(
                actions, "复制释义", lambda: self._copy_saved(meaning)
            ).pack(side="left", padx=(8, 0))
        self.footer.configure(text="Esc 关闭")
        self._reveal()

    def _copy_saved(self, text: str) -> None:
        self.win.clipboard_clear()
        self.win.clipboard_append(text)
        self.cb.get("toast", lambda _m: None)("释义已复制")

    def show_dict_missing(self, word: str, anchor, configured: bool = True) -> None:
        """词典里没有：提示 + 给「用 AI 译」按钮。"""
        self._reset_to_translate(chat_button=False)
        self._mode = "dict"
        if anchor != self._anchor:
            self._user_moved = False
        self._anchor = anchor
        self._dict = None
        self._dict_word = word
        if anchor != self._anchor:
            self._user_moved = False
        self._anchor = anchor
        self.current = None
        self._clear()
        self._dict_editing = False
        self._dict_entry = None
        self.title.configure(text="查词")
        self._label(self.body, word, fg=TEXT, font=(FONT_FAMILY, 16, "bold")).pack(
            fill="x", pady=(2, 4)
        )
        message = (
            "本地词典里没有这个词。"
            if configured
            else "还没配置本地词典：设置 →「词典设置…」添加 MDX。"
        )
        self._label(
            self.body, message, fg=MUTED, font=(FONT_FAMILY, 10)
        ).pack(fill="x", pady=(0, 10))
        self._render_similar(self.body, word, "", anchor)
        actions = tk.Frame(self.body, bg=BG)
        actions.pack(fill="x", pady=(4, 4))
        self._dict_action(actions, "用 AI 译", self._translate_dict_word).pack(side="left")
        self.footer.configure(text="Esc 关闭")
        self._reveal()

    def _focus_dict_entry(self, entry) -> None:
        """强制把键盘焦点交给词头输入框。

        原版页面是原生子窗口，它拿到系统焦点后 Tk 会认为本应用没有输入焦点，
        普通 focus_set 以及点击 Entry 时的非强制 focus 都会被忽略。
        """
        if getattr(self, "_dict_entry", None) is not entry:
            return
        try:
            self.win.focus_force()
        except tk.TclError:  # 控件可能已销毁，刻意忽略
            pass
        try:
            entry.focus_force()
        except tk.TclError:  # 控件可能已销毁，刻意忽略
            pass

    def _edit_dict_word(self) -> None:
        """把词头原地变成输入框，改完回车重新查。"""
        existing = getattr(self, "_dict_entry", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    self._focus_dict_entry(existing)
                    return
            except tk.TclError:  # 控件可能已销毁，刻意忽略
                pass
            self._dict_entry = None
            self._dict_editing = False
        label = getattr(self, "_dict_word_label", None)
        if label is None:
            return
        head = label.master
        self._dict_editing = True
        siblings = [
            w for w in head.winfo_children()
            if w is not label and w.winfo_manager() == "pack"
        ]
        first = siblings[0] if siblings else None
        try:
            entry = tk.Entry(
                head,
                bg=PANEL,
                fg=TEXT,
                insertbackground=TEXT,
                relief="flat",
                font=(FONT_FAMILY, 15),
                width=max(8, min(24, len(self._dict_word) + 2)),
            )
            entry.insert(0, self._dict_word)
            if first is not None:
                entry.pack(side="left", padx=(0, 6), before=first)
            else:
                entry.pack(side="left", padx=(0, 6))
            self._dict_entry = entry
            label.pack_forget()
            try:
                # 先让输入框真正映射出来，否则 focus_force 会被窗口映射过程覆盖
                self.win.update_idletasks()
            except tk.TclError:
                pass
            self._focus_dict_entry(entry)
            entry.select_range(0, "end")
            entry.icursor("end")
            # 原版页面的 WinForms 泵可能在下一拍把焦点抢回 WebView2，补一次
            try:
                entry.after(80, lambda e=entry: self._focus_dict_entry(e))
            except tk.TclError:
                pass

            def restore() -> None:
                self._dict_editing = False
                self._dict_entry = None
                try:
                    entry.destroy()
                except tk.TclError:  # 控件可能已销毁，刻意忽略
                    pass
                try:
                    remaining = [
                        w for w in head.winfo_children()
                        if w is not label and w.winfo_manager() == "pack"
                    ]
                    if remaining:
                        label.pack(side="left", before=remaining[0])
                    else:
                        label.pack(side="left")
                except tk.TclError:  # 控件可能已销毁，刻意忽略
                    pass

            def commit(_event=None):
                text = entry.get().strip()
                restore()
                if text and text != self._dict_word:
                    self._dict_jump(text)
                # 别再冒泡到弹窗的 Enter（收藏）/Esc（关闭）绑定
                return "break"

            def cancel(_event=None):
                restore()
                return "break"

            def on_focus_out(_event=None) -> None:
                # 刚创建时窗口映射/激活会短暂把焦点交给 toplevel，不能立刻销毁；
                # 稍后确认焦点确实离开了这个弹窗（比如点了别的窗口）再收起。
                def check() -> None:
                    try:
                        focused = self.win.focus_get()
                    except tk.TclError:
                        focused = None
                    if focused is entry:
                        return
                    if focused is not None:
                        try:
                            if focused.winfo_toplevel() is self.win:
                                return
                        except tk.TclError:
                            pass
                    cancel()

                try:
                    entry.after(150, check)
                except tk.TclError:
                    cancel()

            entry.bind("<Return>", commit)
            entry.bind("<Escape>", cancel)
            entry.bind("<FocusOut>", on_focus_out)
            entry.bind(
                "<Button-1>",
                lambda _e, w=entry: w.focus_force(),
                add="+",
            )
        except Exception:
            self._dict_editing = False

    def _render_similar(self, parent, word: str, lang: str, anchor) -> None:
        """没查到词时列相近的词；模糊搜索放到后台，避免卡住弹窗。"""
        cb = self.cb.get("fuzzy")
        if cb is None:
            return
        if getattr(self, "_similar_queue", None) is None:
            self._similar_queue = queue.Queue()
        self._similar_gen = getattr(self, "_similar_gen", 0) + 1
        generation = self._similar_gen
        box = tk.Frame(parent, bg=BG)
        box.pack(fill="x", pady=(4, 4))
        self._similar_box = box
        self._label(box, "相近的词", fg=MUTED, font=(FONT_FAMILY, 8)).pack(
            fill="x", pady=(0, 4)
        )
        threading.Thread(
            target=self._similar_worker,
            args=(generation, word, lang, cb),
            daemon=True,
            name="fuzzy-popup",
        ).start()
        if getattr(self, "_similar_poll_job", None) is None:
            self._similar_poll_job = self.win.after(80, self._poll_similar)

    def _similar_worker(self, generation: int, word: str, lang: str, cb) -> None:
        try:
            items = cb(word, lang)
        except Exception:  # noqa: BLE001 - 相近词失败不影响词条
            items = []
        self._similar_queue.put((generation, word, items))

    def _poll_similar(self) -> None:
        self._similar_poll_job = None
        try:
            if not self.win.winfo_exists():
                return
        except tk.TclError:
            return
        latest = None
        while True:
            try:
                item = self._similar_queue.get_nowait()
            except queue.Empty:
                break
            if item[0] == getattr(self, "_similar_gen", 0):
                latest = item
        if latest is not None:
            _generation, word, items = latest
            box = getattr(self, "_similar_box", None)
            try:
                exists = box is not None and box.winfo_exists()
            except tk.TclError:
                exists = False
            if exists:
                for child in box.winfo_children():
                    child.destroy()
                rows = [
                    it
                    for it in (items or [])
                    if (it.get("word") or "").lower() != word.lower()
                ]
                if rows:
                    self._render_similar_rows(box, rows)
                else:
                    box.destroy()
                    self._similar_box = None
        try:
            self._similar_poll_job = self.win.after(120, self._poll_similar)
        except tk.TclError:
            self._similar_poll_job = None

    def _render_similar_rows(self, box, rows: list[dict]) -> None:
        for item in rows[:8]:
            line = tk.Frame(box, bg=BG)
            line.pack(fill="x", pady=1)
            name = item.get("word") or ""
            name_label = self._label(
                line, name, fg=TEXT, font=(FONT_FAMILY, 10, "bold")
            )
            name_label.pack(side="left")
            name_label.configure(cursor="hand2")
            name_label.bind("<Button-1>", lambda _e, w=name: self._dict_jump(w))
            pos = (item.get("pos") or "").strip()
            if pos:
                self._label(line, pos, fg=ACCENT, font=(FONT_FAMILY, 8)).pack(
                    side="left", padx=(8, 0)
                )
            gloss = (item.get("gloss") or "").strip()
            if gloss:
                self._label(line, gloss, fg=MUTED, font=(FONT_FAMILY, 9)).pack(
                    side="left", padx=(10, 0)
                )

    def _dict_jump(self, word: str) -> None:
        """点原形/变位形式：让宿主再查一次这个词。"""
        word = (word or "").strip()
        if not word:
            return
        cb = self.cb.get("dict_lookup")
        if cb is not None:
            cb(word)

    def _save_dict_word(self, star=None) -> None:
        entry = self._dict or {}
        senses = entry.get("senses") or []
        first = senses[0] if senses else {}
        lang = entry.get("lang") or self._lang or ""
        finder = self.cb.get("find_word")
        remover = self.cb.get("remove_word")
        existing = finder(lang, self._dict_word) if finder else None
        if existing and remover:
            remover(lang, self._dict_word)
            if star is not None:
                try:
                    star.configure(text="☆", fg=ACCENT)
                except tk.TclError:  # 控件可能已销毁，刻意忽略
                    pass
            self.footer.configure(text=f"已从生词本移除：{self._dict_word}")
            self.cb.get("toast", lambda _m: None)(f"已取消收藏 {self._dict_word}")
            return
        saver = self.cb.get("save_word")
        if not saver:
            return
        result = saver(
            {
                "lang": entry.get("lang") or self._lang or "",
                "word": self._dict_word,
                "lemma": entry.get("matched") or self._dict_word,
                "reading": entry.get("phonetic") or "",
                "pos": first.get("pos") or "",
                "meaning": first.get("definition_cn") or first.get("definition") or "",
                "sentence": "",
                "book": "",
                "dict_source": entry.get("source") or "",
                "dict_meaning": first.get("definition_cn") or first.get("definition") or "",
                "dict_example": first.get("example") or "",
                "dict_example_cn": first.get("example_cn") or "",
                "audio_key": entry.get("audio_key") or "",
                "dict_id": entry.get("dict_id") or "",
            }
        )
        if star is not None:
            try:
                star.configure(text="★", fg="#f5c542")
            except tk.TclError:  # 控件可能已销毁，刻意忽略
                pass
        self.footer.configure(text=f"★ 已加入生词本：{self._dict_word}")
        self.cb.get("toast", lambda _m: None)(
            f"已收藏 {self._dict_word}（{result.get('total', 0)} 个）"
        )

    def _translate_dict_word(self) -> None:
        word = self._dict_word
        if not word:
            return
        self.hide()
        self.cb.get("manual_translate", lambda _t: None)(word)
