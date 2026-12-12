"""Main panel: the dictionary suggestion popup and its keyboard handling."""

from __future__ import annotations

import logging
import queue
import threading
import tkinter as tk

from .theme import (
    ACCENT,
    BG,
    FONT_FAMILY,
    MUTED,
    PANEL,
    PANEL_ALT,
    TEXT,
)

log = logging.getLogger("rc")


class PanelSuggestMixin:
    def _on_suggest_key(self, event) -> str:
        if not self._suggest_rows:
            if event.keysym in ("Down", "Up"):
                self._reshow_suggestions()
                return "break" if self._suggest_rows else ""
            if event.keysym == "Return":
                # 没有建议列表时，回车直接查词，不必去点「查」
                self._hide_suggestions()
                self._lookup_dict(record=True)
                return "break"
            return ""
        rows = self._suggest_rows
        if event.keysym == "Down":
            self._suggest_index = (self._suggest_index + 1) % len(rows)
        elif event.keysym == "Up":
            self._suggest_index = (self._suggest_index - 1) % len(rows)
        elif event.keysym == "Escape":
            self._hide_suggestions()
            return "break"
        elif event.keysym == "Return":
            if 0 <= self._suggest_index < len(rows):
                word = self._suggest_items[self._suggest_index]["word"]
                self._accept_suggestion(word)
                return "break"
            self._hide_suggestions()
            self._lookup_dict(record=True)
            return "break"
        self._highlight_suggestion()
        return "break"

    def _highlight_suggestion(self) -> None:
        for index, row in enumerate(self._suggest_rows):
            color = PANEL_ALT if index == self._suggest_index else PANEL
            try:
                row.configure(bg=color)
                for child in row.winfo_children():
                    child.configure(bg=color)
            except tk.TclError:  # 控件可能已销毁，刻意忽略
                pass

    def _route_wheel(self, event) -> str:
        """滚轮按鼠标位置分派：内容区 → 内容区，对话区 → 对话区。"""
        try:
            px, py = self.win.winfo_pointerxy()
        except tk.TclError:
            return "break"
        step = int(-event.delta / 120) or 0
        if step == 0:
            return "break"

        def inside(widget) -> bool:
            try:
                if not widget.winfo_ismapped():
                    return False
                x0 = widget.winfo_rootx()
                y0 = widget.winfo_rooty()
                return x0 <= px <= x0 + widget.winfo_width() and y0 <= py <= y0 + widget.winfo_height()
            except tk.TclError:
                return False

        if inside(self.canvas):
            self._scroll_pane(self.canvas, self.chat_body, step * 2)
            return "break"
        self._scroll_pane(self.content_canvas, self.content, step * 2)
        return "break"

    def _log_click(self, event) -> None:
        try:
            import logging

            logging.getLogger("click").info(
                "panel click widget=%s class=%s xy=%s,%s",
                event.widget, event.widget.winfo_class(), event.x, event.y,
            )
        except (tk.TclError, ValueError) as exc:  # noqa: BLE001 - 调试日志失败不处理
            log.debug("记录面板点击失败: %s", exc)

    def _dismiss_on_click(self, event=None) -> None:
        widget = getattr(event, "widget", None)
        if widget is self.dict_input:
            return
        if self._suggest_rows:
            self._hide_suggestions()
        self._blur_dict_input()

    def _blur_dict_input(self) -> None:
        """点别处 / 切页签时让搜索框失焦，避免光标一直闪。"""
        try:
            if self.win.focus_get() is self.dict_input:
                self.win.focus_set()
        except tk.TclError:  # 控件可能已销毁，刻意忽略
            pass

    def _on_dict_input_click(self, _event=None) -> None:
        """点回搜索框：强制拿回键盘焦点（先失焦再点回来时普通 focus 可能不生效）。"""
        try:
            self.dict_input.focus_force()
        except tk.TclError:  # 控件可能已销毁，刻意忽略
            pass
        try:
            self.win.after(20, self._reshow_suggestions)
        except tk.TclError:  # 控件可能已销毁，刻意忽略
            pass

    def _reshow_suggestions(self) -> None:
        """不用重新输入：点输入框 / 按 ↓ 就能把建议重新唤出来。"""
        if not self._suggest_rows and self.dict_input.get().strip():
            self._update_suggestions()

    def _on_main_focus_out(self, _event=None) -> None:
        self.win.after(220, self._hide_suggest_if_unfocused)

    def _hide_suggest_if_unfocused(self) -> None:
        if not self._suggest_rows:
            return
        try:
            focused = self.win.focus_get()
        except tk.TclError:
            focused = None
        if focused is None:
            self._hide_suggestions()

    def _suggest_wheel(self, event) -> str:
        self._scroll_pane(
            self.suggest_canvas, self.suggest_body, int(-event.delta / 120)
        )
        return "break"

    def _suggest_bind_all(self, widget) -> None:
        widget.bind("<MouseWheel>", self._suggest_wheel)
        for child in widget.winfo_children():
            self._suggest_bind_all(child)

    def _hide_suggestions(self) -> None:
        self._suggest_gen = getattr(self, "_suggest_gen", 0) + 1
        for row in self._suggest_rows:
            try:
                row.destroy()
            except tk.TclError:  # 控件可能已销毁，刻意忽略
                pass
        self._suggest_rows = []
        self._suggest_items = []
        self._suggest_index = -1
        was_mapped = False
        try:
            was_mapped = bool(self.suggest_box.winfo_ismapped())
            self.suggest_box.pack_forget()
            self.suggest_canvas.configure(height=0)
        except tk.TclError:  # 控件可能已销毁，刻意忽略
            pass
        if was_mapped:
            self._sync_content_scroll()

    def _accept_suggestion(self, word: str) -> None:
        self._hide_suggestions()
        self.dict_input.delete(0, "end")
        self.dict_input.insert(0, word)
        self._last_dict_text = word
        self._lookup_dict(record=True)
        try:
            self.dict_input.icursor("end")
            self.dict_input.focus_set()
            self._sync_content_scroll()
        except tk.TclError:  # 控件可能已销毁，刻意忽略
            pass

    def _update_suggestions(self) -> None:
        word = self.dict_input.get().strip()
        # 先不收起旧列表：等新结果回来原地替换，避免页面先往上一跳再往下一跳。
        self._suggest_gen = getattr(self, "_suggest_gen", 0) + 1
        generation = self._suggest_gen
        if len(word) < 1 or not self.service.has_dictionaries():
            self._hide_suggestions()
            return
        if getattr(self, "_suggest_queue", None) is None:
            self._suggest_queue = queue.Queue()
        self._ensure_suggest_poll()
        threading.Thread(
            target=self._suggest_worker,
            args=(generation, word),
            daemon=True,
            name="fuzzy-suggest",
        ).start()

    def _suggest_worker(self, generation: int, word: str) -> None:
        try:
            items = self.service.fuzzy_lookup(word, None, 10)
        except Exception:  # noqa: BLE001 - 建议失败不影响查词
            items = []
        suggestions = getattr(self, "_suggest_queue", None)
        if suggestions is None:
            suggestions = queue.Queue()
            self._suggest_queue = suggestions
        suggestions.put((generation, word, items))

    def _ensure_suggest_poll(self) -> None:
        if getattr(self, "_suggest_poll_job", None) is not None:
            return
        self._suggest_poll_job = self.win.after(60, self._poll_suggestions)

    def _poll_suggestions(self) -> None:
        self._suggest_poll_job = None
        try:
            if not self.win.winfo_exists():
                return
        except tk.TclError:
            return
        latest = None
        suggestions = getattr(self, "_suggest_queue", None)
        if suggestions is not None:
            while True:
                try:
                    item = suggestions.get_nowait()
                except queue.Empty:
                    break
                if item[0] == getattr(self, "_suggest_gen", 0):
                    latest = item
        if latest is not None:
            _generation, word, items = latest
            if self.dict_input.get().strip() == word:
                if items:
                    self._render_suggestions(items)
                else:
                    self._hide_suggestions()
                    if word and word != getattr(self, "_suggest_autolookup_word", ""):
                        # 同一个词只自动查一次，反复点输入框不会反复重渲染
                        self._suggest_autolookup_word = word
                        self._lookup_dict()
        try:
            self._suggest_poll_job = self.win.after(120, self._poll_suggestions)
        except tk.TclError:
            self._suggest_poll_job = None

    def _render_suggestions(self, items: list[dict]) -> None:
        for row in self._suggest_rows:
            try:
                row.destroy()
            except tk.TclError:
                pass
        self._suggest_rows = []
        self._suggest_index = -1
        self._suggest_items = items
        for item in items:
            row = tk.Frame(self.suggest_body, bg=PANEL)
            row.pack(fill="x")
            name = item.get("word") or ""
            name_label = tk.Label(
                row, text=name, bg=PANEL, fg=TEXT,
                font=(FONT_FAMILY, 10, "bold"), anchor="w",
            )
            name_label.pack(side="left", padx=(10, 0), pady=3)
            labels = [name_label]
            pos = (item.get("pos") or "").strip()
            if pos:
                pos_label = tk.Label(
                    row, text=pos, bg=PANEL, fg=ACCENT, font=(FONT_FAMILY, 8)
                )
                pos_label.pack(side="left", padx=(8, 0))
                labels.append(pos_label)
            gloss = (item.get("gloss") or "").strip()
            if gloss:
                gloss_label = tk.Label(
                    row, text=gloss[:42], bg=PANEL, fg=MUTED,
                    font=(FONT_FAMILY, 9), anchor="w",
                )
                gloss_label.pack(side="left", padx=(10, 0))
                labels.append(gloss_label)
            for widget in [row] + labels:
                widget.configure(cursor="hand2")
                widget.bind("<Button-1>", lambda _e, w=name: self._accept_suggestion(w))
            self._suggest_rows.append(row)
        self._suggest_bind_all(self.suggest_body)
        self.suggest_canvas.yview_moveto(0.0)
        self.win.update_idletasks()
        height = min(self.suggest_body.winfo_reqheight() + 2, 300)
        self.suggest_canvas.configure(height=height)
        if not self.suggest_box.winfo_ismapped():
            self.suggest_box.pack(fill="x", pady=(4, 0), before=self.dict_result)
        self._sync_content_scroll()

    def _render_fuzzy(self, word: str, lang: str | None, exclude: str = "") -> None:
        """在查词结果下面列相近的词（前缀/纠错/重音归一）。"""
        try:
            items = self.service.fuzzy_lookup(word, lang, 12)
        except Exception:
            items = []
        exclude_norm = (exclude or "").strip().lower()
        rows = [it for it in items if (it.get("word") or "").lower() != exclude_norm]
        if not rows:
            return
        box = tk.Frame(self.dict_result, bg=BG)
        box.pack(fill="x", pady=(10, 2))
        tk.Label(
            box, text="相近的词", bg=BG, fg=MUTED, font=(FONT_FAMILY, 8), anchor="w"
        ).pack(fill="x", pady=(0, 4))
        for item in rows:
            line = tk.Frame(box, bg=BG)
            line.pack(fill="x", pady=1)
            name = item.get("word") or ""
            name_label = tk.Label(
                line, text=name, bg=BG, fg=TEXT, font=(FONT_FAMILY, 10, "bold"),
                anchor="w", cursor="hand2",
            )
            name_label.pack(side="left")
            pos = (item.get("pos") or "").strip()
            if pos:
                tk.Label(
                    line, text=pos, bg=BG, fg=ACCENT, font=(FONT_FAMILY, 8)
                ).pack(side="left", padx=(8, 0))
            gloss = (item.get("gloss") or "").strip()
            if gloss:
                tk.Label(
                    line, text=gloss, bg=BG, fg=MUTED, font=(FONT_FAMILY, 9),
                    anchor="w",
                ).pack(side="left", padx=(10, 0))
            name_label.bind("<Button-1>", lambda _e, w=name: self._dict_lookup_word(w))
