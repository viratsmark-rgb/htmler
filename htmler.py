import os
import re
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

MAX_HIGHLIGHT_CHARS = 250_000
WARN_FILE_BYTES = 2 * 1024 * 1024  # 2 МБ
MAX_LINE_NUMBERS = 50_000

HTML_TAGS = [
    "!DOCTYPE", "a", "article", "aside", "body", "br", "button", "div",
    "footer", "h1", "h2", "h3", "head", "header", "hr", "html", "img",
    "input", "label", "li", "link", "main", "meta", "nav", "ol", "p",
    "script", "section", "span", "strong", "style", "table", "td",
    "textarea", "th", "title", "tr", "ul",
]

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}

TAG_EXPLANATIONS = {
    "!doctype": "Указывает браузеру, что документ написан на современном HTML5.",
    "html": "Корневой элемент всей страницы; внутрь кладут head и body.",
    "head": "Служебный блок: кодировка, заголовок вкладки, подключение CSS и скриптов.",
    "meta": "Метаданные страницы (например, кодировка UTF-8 или настройки адаптива).",
    "title": "Заголовок, который отображается на вкладке браузера и в поиске.",
    "link": "Подключает внешние ресурсы — чаще всего таблицы стилей (CSS) или иконки.",
    "style": "Встроенные CSS-правила прямо внутри HTML-документа.",
    "script": "Подключает или содержит JavaScript-код для логики и интерактивности.",
    "body": "Видимая часть страницы: всё, что реально рисуется в окне браузера.",
    "header": "Шапка страницы или раздела (логотип, вводный заголовок, поиск).",
    "nav": "Блок навигации с основными ссылками по сайту.",
    "main": "Главное уникальное содержимое страницы (без повторяющихся шапки и подвала).",
    "section": "Тематический раздел документа, обычно со своим заголовком.",
    "article": "Самодостаточный контент: статья, пост, карточка товара или комментарий.",
    "aside": "Боковая колонка или дополнительная информация рядом с основным текстом.",
    "footer": "Подвал страницы или раздела: копирайт, контакты, служебные ссылки.",
    "h1": "Главный заголовок страницы (обычно один на документ).",
    "h2": "Подзаголовок второго уровня — делит текст на крупные части.",
    "h3": "Подзаголовок третьего уровня внутри раздела h2.",
    "p": "Обычный абзац текста.",
    "a": "Гиперссылка — переход на другую страницу, файл или якорь.",
    "img": "Картинка. Обязательно проверяй src (путь) и alt (описание).",
    "button": "Кнопка для действий на странице (отправка формы, открытие меню и т.д.).",
    "input": "Поле ввода данных (текст, пароль, чекбокс, email и др.).",
    "label": "Подпись к полю формы; связывает текст с input для удобства и доступности.",
    "textarea": "Многострочное текстовое поле.",
    "div": "Нейтральный блочный контейнер для группировки элементов и стилей.",
    "span": "Нейтральный строчный контейнер для куска текста внутри строки.",
    "strong": "Важный текст (обычно выделяется жирным и имеет смысловой вес).",
    "ul": "Маркированный список.",
    "ol": "Нумерованный список.",
    "li": "Элемент списка внутри ul или ol.",
    "table": "Таблица для табличных данных.",
    "tr": "Строка таблицы.",
    "th": "Ячейка-заголовок строки или столбца таблицы.",
    "td": "Обычная ячейка данных в таблице.",
    "br": "Принудительный перенос строки.",
    "hr": "Горизонтальный разделитель.",
}

ATTR_EXPLANATIONS = {
    "href": "адрес перехода (URL или якорь)",
    "src": "путь к файлу изображения, скрипта или медиа",
    "alt": "альтернативный текст, если картинка не загрузилась или её читает скринридер",
    "lang": "язык документа (помогает поиску, переводу и синтезу речи)",
    "charset": "кодировка символов (UTF-8 поддерживает кириллицу и эмодзи)",
    "type": "тип элемента или содержимого (например, text, submit, email)",
    "class": "имя класса для стилей в CSS и поиска в JS",
    "id": "уникальный идентификатор элемента на странице",
    "placeholder": "подсказка внутри пустого поля ввода",
}

BOILERPLATE = """<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <title>Документ</title>
</head>
<body>
  <h1>Привет, мир</h1>
  <p>Начни писать здесь.</p>
</body>
</html>
"""


def resource_path(filename: str) -> str:
    """Путь к ресурсу как при обычном запуске, так и внутри PyInstaller."""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, filename)


class HtmlerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Htmler")
        self.root.geometry("1020x740")
        self.icon_path = resource_path("icon.ico")
        self._apply_icon(self.root)

        self.current_file = None
        self.autocomplete_win = None
        self.autocomplete_listbox = None
        self._highlight_job = None
        self._last_line_count = None

        self._build_ui()
        self._bind_events()
        self.editor.insert("1.0", BOILERPLATE)
        self._schedule_highlight()
        self._update_line_numbers()

    def _apply_icon(self, window: tk.Misc):
        """Ставит icon.ico на главное и любое дочернее окно."""
        if not os.path.exists(self.icon_path):
            return
        try:
            if sys.platform.startswith("win"):
                window.iconbitmap(default=self.icon_path)
                window.iconbitmap(self.icon_path)
            else:
                window.iconbitmap(self.icon_path)
        except tk.TclError:
            pass

    def _build_ui(self):
        toolbar = ttk.Frame(self.root, padding=6)
        toolbar.pack(fill="x")

        ttk.Button(toolbar, text="Открыть", command=self.open_file).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Сохранить", command=self.save_file).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Шаблон HTML5", command=self.insert_boilerplate).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Подсказки (Ctrl+Space)", command=self.show_autocomplete).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Что значит строка (Ctrl+E)", command=self.explain_selection).pack(side="left", padx=2)
        ttk.Button(toolbar, text="В браузер (Ctrl+R)", command=self.preview_in_browser).pack(side="left", padx=8)

        body = ttk.Frame(self.root)
        body.pack(fill="both", expand=True)

        self.line_numbers = tk.Text(
            body,
            width=4,
            padx=6,
            pady=8,
            takefocus=0,
            border=0,
            background="#181a1f",
            foreground="#5c6370",
            font=("Consolas", 12),
            state="disabled",
        )
        self.line_numbers.pack(side="left", fill="y")

        self.editor = tk.Text(
            body,
            undo=True,
            maxundo=-1,
            padx=10,
            pady=8,
            wrap="word",
            background="#21252b",
            foreground="#abb2bf",
            insertbackground="#528bff",
            selectbackground="#3e4451",
            font=("Consolas", 12),
            border=0,
        )
        self.editor.pack(side="left", fill="both", expand=True)

        y_scroll = ttk.Scrollbar(body, orient="vertical", command=self._on_scroll_y)
        y_scroll.pack(side="right", fill="y")
        self.editor.configure(yscrollcommand=y_scroll.set)

        self.editor.tag_configure("tag", foreground="#e06c75")
        self.editor.tag_configure("attr", foreground="#d19a66")
        self.editor.tag_configure("string", foreground="#98c379")
        self.editor.tag_configure("comment", foreground="#5c6370", font=("Consolas", 12, "italic"))

        explain_frame = ttk.LabelFrame(self.root, text="Объяснение строки", padding=(8, 4))
        explain_frame.pack(fill="x", padx=6, pady=(4, 0))

        self.explanation_box = tk.Text(
            explain_frame,
            height=4,
            wrap="word",
            background="#1b1e24",
            foreground="#d7dae0",
            font=("Consolas", 11),
            border=0,
            state="disabled",
        )
        self.explanation_box.pack(fill="x")

        self.status = ttk.Label(self.root, text="Готово — Htmler", anchor="w", padding=(8, 4))
        self.status.pack(fill="x")

    def _bind_events(self):
        self.editor.bind("<KeyRelease>", self._on_key_release)
        self.editor.bind(">", self._on_gt)
        self.editor.bind('"', lambda e: self._auto_pair('"'))
        self.editor.bind("'", lambda e: self._auto_pair("'"))
        self.editor.bind("<Control-space>", lambda e: self.show_autocomplete() or "break")
        self.editor.bind("<Control-e>", lambda e: self.explain_selection() or "break")
        self.editor.bind("<Control-r>", lambda e: self.preview_in_browser() or "break")
        self.editor.bind("<Control-s>", lambda e: self.save_file() or "break")
        self.editor.bind("<Button-1>", self._hide_autocomplete)
        self.editor.bind("<Escape>", self._hide_autocomplete)

    def _on_scroll_y(self, *args):
        self.editor.yview(*args)
        self.line_numbers.yview(*args)

    def _update_line_numbers(self):
        line_count = int(self.editor.index("end-1c").split(".")[0])
        if self._last_line_count == line_count:
            self.line_numbers.yview_moveto(self.editor.yview()[0])
            return
        self._last_line_count = line_count

        limit = min(line_count, MAX_LINE_NUMBERS)
        lines = "\n".join(str(i) for i in range(1, limit + 1))
        if line_count > MAX_LINE_NUMBERS:
            lines += "\n..."

        width = max(4, len(str(limit)) + 1)
        self.line_numbers.configure(state="normal", width=width)
        self.line_numbers.delete("1.0", "end")
        self.line_numbers.insert("1.0", lines)
        self.line_numbers.configure(state="disabled")
        self.line_numbers.yview_moveto(self.editor.yview()[0])

    def _auto_pair(self, char: str):
        self.editor.insert("insert", char + char)
        self.editor.mark_set("insert", "insert-1c")
        return "break"

    def _on_gt(self, event):
        self.editor.insert("insert", ">")
        line_text = self.editor.get("insert linestart", "insert")
        last_lt = line_text.rfind("<")
        if last_lt == -1:
            return "break"

        inside = line_text[last_lt + 1 : -1].strip()
        if not inside or inside.startswith(("/", "!", "?")) or inside.endswith("/"):
            return "break"

        tag_name = inside.split()[0].lower()
        if tag_name in VOID_TAGS:
            return "break"

        after = self.editor.get("insert", "insert+30c")
        if f"</{tag_name}>" in after:
            return "break"

        pos = self.editor.index("insert")
        self.editor.insert("insert", f"</{tag_name}>")
        self.editor.mark_set("insert", pos)
        return "break"

    def _on_key_release(self, event):
        if event.keysym in ("Up", "Down", "Return", "Escape") and self.autocomplete_win:
            if event.keysym == "Return":
                self._apply_autocomplete()
            return
        self._update_line_numbers()
        self._schedule_highlight()
        if event.char == "<":
            self.show_autocomplete()

    def _schedule_highlight(self):
        if self._highlight_job:
            self.root.after_cancel(self._highlight_job)
        self._highlight_job = self.root.after(80, self._highlight_syntax)

    def _highlight_syntax(self):
        content = self.editor.get("1.0", "end-1c")
        if len(content) > MAX_HIGHLIGHT_CHARS:
            return

        for tag in ("tag", "attr", "string", "comment"):
            self.editor.tag_remove(tag, "1.0", "end")

        def add_ranges(ranges, tag_name):
            if not ranges:
                return
            args = []
            for start, end in ranges:
                args.extend((f"1.0+{start}c", f"1.0+{end}c"))
            self.editor.tag_add(tag_name, *args)

        comment_ranges = [(m.start(), m.end()) for m in re.finditer(r"<!--[\s\S]*?-->", content)]
        tag_ranges = [(m.start(), m.end()) for m in re.finditer(r"</?[A-Za-z!][A-Za-z0-9-]*|/?>", content)]

        attr_ranges = []
        string_ranges = []
        for m in re.finditer(r"<[A-Za-z][^>]*>", content):
            tag_body = m.group(0)
            offset = m.start()
            for am in re.finditer(r"\s([A-Za-z-:]+)\s*=", tag_body):
                attr_ranges.append((offset + am.start(1), offset + am.end(1)))
            for sm in re.finditer(r'(".*?"|\'.*?\')', tag_body):
                string_ranges.append((offset + sm.start(), offset + sm.end()))

        add_ranges(comment_ranges, "comment")
        add_ranges(tag_ranges, "tag")
        add_ranges(attr_ranges, "attr")
        add_ranges(string_ranges, "string")

    def show_autocomplete(self):
        self._hide_autocomplete()
        line_text = self.editor.get("insert linestart", "insert")
        lt_pos = line_text.rfind("<")
        prefix = line_text[lt_pos + 1 :].lower() if lt_pos != -1 else ""

        matches = [t for t in HTML_TAGS if t.lower().startswith(prefix)] or HTML_TAGS

        bbox = self.editor.bbox("insert")
        if not bbox:
            return
        x, y, _, h = bbox
        abs_x = self.editor.winfo_rootx() + x
        abs_y = self.editor.winfo_rooty() + y + h

        self.autocomplete_win = tk.Toplevel(self.root)
        self._apply_icon(self.autocomplete_win)
        self.autocomplete_win.wm_overrideredirect(True)
        self.autocomplete_win.geometry(f"200x160+{abs_x}+{abs_y}")

        self.autocomplete_listbox = tk.Listbox(
            self.autocomplete_win,
            background="#2c313a",
            foreground="#abb2bf",
            selectbackground="#528bff",
            font=("Consolas", 11),
            border=0,
        )
        self.autocomplete_listbox.pack(fill="both", expand=True)
        for item in matches:
            self.autocomplete_listbox.insert("end", item)
        self.autocomplete_listbox.selection_set(0)
        self.autocomplete_listbox.bind("<Double-Button-1>", lambda e: self._apply_autocomplete())
        self.autocomplete_listbox.bind("<Return>", lambda e: self._apply_autocomplete())

    def _apply_autocomplete(self, event=None):
        if not self.autocomplete_listbox:
            return
        sel = self.autocomplete_listbox.curselection()
        if not sel:
            return
        tag = self.autocomplete_listbox.get(sel[0])

        line_text = self.editor.get("insert linestart", "insert")
        lt_pos = line_text.rfind("<")
        if lt_pos != -1:
            start_idx = f"insert linestart+{lt_pos + 1}c"
            self.editor.delete(start_idx, "insert")

        if tag == "!DOCTYPE":
            self.editor.insert("insert", "!DOCTYPE html>")
        elif tag in VOID_TAGS:
            self.editor.insert("insert", f"{tag}>")
        else:
            pos_before = self.editor.index("insert")
            self.editor.insert("insert", f"{tag}></{tag}>")
            self.editor.mark_set("insert", f"{pos_before}+{len(tag)}c")

        self._hide_autocomplete()
        self._schedule_highlight()

    def _hide_autocomplete(self, event=None):
        if self.autocomplete_win:
            self.autocomplete_win.destroy()
            self.autocomplete_win = None
            self.autocomplete_listbox = None

    def explain_selection(self):
        try:
            snippet = self.editor.get("sel.first", "sel.last")
        except tk.TclError:
            snippet = self.editor.get("insert linestart", "insert lineend")

        cleaned = snippet.strip()
        if not cleaned:
            self._set_explanation("Выдели строку или поставь курсор на непустую строку HTML.")
            return

        parts = []
        if cleaned.startswith("<!--") and cleaned.endswith("-->"):
            parts.append("HTML-комментарий: браузер его не отображает, он нужен только разработчикам.")
        else:
            tags_found = re.findall(r"</?([A-Za-z!][A-Za-z0-9-]*)", cleaned)
            if tags_found:
                seen = []
                for t in tags_found:
                    tl = t.lower()
                    if tl not in seen:
                        seen.append(tl)
                for tl in seen:
                    desc = TAG_EXPLANATIONS.get(tl, "HTML-тег (встроенного описания в словаре пока нет).")
                    role = "закрывающий тег" if f"</{tl}" in cleaned.lower() else "тег"
                    parts.append(f"<{tl}> ({role}) — {desc}")
            else:
                parts.append("Обычный текст без тегов (внутри body отобразится как текст).")

            attrs_found = []
            for tag_block in re.findall(r"<[A-Za-z][^>]*>", cleaned):
                for attr in re.findall(r"\s([A-Za-z-:]+)\s*=", tag_block):
                    al = attr.lower()
                    if al not in attrs_found:
                        attrs_found.append(al)
            if attrs_found:
                attr_lines = [
                    f"• {a}: {ATTR_EXPLANATIONS.get(a, 'атрибут, уточняющий поведение элемента')}"
                    for a in attrs_found
                ]
                parts.append("Атрибуты: " + "; ".join(attr_lines))

            if re.search(r"<img\b", cleaned, re.I) and not re.search(r"\balt\s*=", cleaned, re.I):
                parts.append("Подсказка: у <img> не хватает атрибута alt.")

        self._set_explanation(f"Строка: {cleaned}\n" + "\n".join(parts))

    def _set_explanation(self, text: str):
        self.explanation_box.configure(state="normal")
        self.explanation_box.delete("1.0", "end")
        self.explanation_box.insert("1.0", text)
        self.explanation_box.configure(state="disabled")

    def insert_boilerplate(self):
        if messagebox.askyesno("Htmler — Шаблон", "Заменить текущий текст базовым шаблоном HTML5?"):
            self.editor.delete("1.0", "end")
            self.editor.insert("1.0", BOILERPLATE)
            self._last_line_count = None
            self._update_line_numbers()
            self._schedule_highlight()

    def open_file(self):
        path = filedialog.askopenfilename(
            filetypes=[("HTML files", "*.html *.htm"), ("All files", "*.*")]
        )
        if not path:
            return

        try:
            size = os.path.getsize(path)
            if size > WARN_FILE_BYTES:
                ok = messagebox.askyesno(
                    "Htmler — Большой файл",
                    f"Файл весит ~{size / (1024 * 1024):.1f} МБ. "
                    "Открытие может занять время, а подсветка синтаксиса отключится. Продолжить?",
                )
                if not ok:
                    return

            self.status.config(text="Загрузка файла...")
            self.root.update_idletasks()

            with open(path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except OSError as exc:
            messagebox.showerror("Htmler — Ошибка", f"Не удалось прочитать файл:\n{exc}")
            self.status.config(text="Ошибка открытия")
            return

        if self._highlight_job:
            self.root.after_cancel(self._highlight_job)
            self._highlight_job = None

        self.editor.configure(undo=False, autoseparators=False)
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", content)
        self.editor.configure(undo=True, autoseparators=True)
        self.editor.edit_reset()

        self.current_file = path
        self._last_line_count = None
        self._update_line_numbers()

        if len(content) > MAX_HIGHLIGHT_CHARS:
            for tag in ("tag", "attr", "string", "comment"):
                self.editor.tag_remove(tag, "1.0", "end")
            self.status.config(
                text=f"Открыт: {path} (подсветка отключена — файл слишком большой)"
            )
        else:
            self._highlight_syntax()
            self.status.config(text=f"Открыт: {path}")

    def save_file(self):
        path = self.current_file or filedialog.asksaveasfilename(
            defaultextension=".html",
            filetypes=[("HTML files", "*.html"), ("All files", "*.*")],
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.editor.get("1.0", "end-1c"))
        self.current_file = path
        self.status.config(text=f"Сохранено: {path}")

    def preview_in_browser(self):
        content = self.editor.get("1.0", "end-1c")
        fd, temp_path = tempfile.mkstemp(suffix=".html", prefix="htmler_")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        webbrowser.open(f"file://{temp_path}")
        self.status.config(text="Открыто в браузере (временный файл)")


if __name__ == "__main__":
    root = tk.Tk()
    HtmlerApp(root)
    root.mainloop()