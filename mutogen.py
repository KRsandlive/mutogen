"""
FLAC 앨범 정리 도구 - 토스 디자인 시스템 기반 GUI
의존성: pip install mutagen syncedlyrics pillow
"""

import os
import re
import sys
import threading
import tkinter as tk
from tkinter import filedialog, font as tkfont
from PIL import Image, ImageTk, ImageDraw, ImageFilter
import io

try:
    import syncedlyrics
    HAS_SYNCEDLYRICS = True
except ImportError:
    HAS_SYNCEDLYRICS = False

try:
    from mutagen.flac import FLAC, Picture
    HAS_MUTAGEN = True
except ImportError:
    HAS_MUTAGEN = False


# ═══════════════════════════════════════════════════════════════
#  토스 디자인 토큰
# ═══════════════════════════════════════════════════════════════
T = {
    # 배경
    "bg":           "#F9FAFB",
    "surface":      "#FFFFFF",
    "surface_gray": "#F2F4F6",

    # 브랜드
    "blue":         "#3182F6",
    "blue_light":   "#EBF3FE",
    "blue_dark":    "#1B64DA",

    # 텍스트
    "text_primary":   "#191F28",
    "text_secondary": "#4E5968",
    "text_tertiary":  "#8B95A1",
    "text_disabled":  "#C5CBD2",

    # 시맨틱
    "success":  "#00C851",
    "success_bg":"#E8FAF0",
    "warning":  "#FF8800",
    "warning_bg":"#FFF4E5",
    "error":    "#F04452",
    "error_bg": "#FFF0F0",

    # 선/구분선
    "border":   "#E5E8EB",
    "divider":  "#F2F4F6",
}

# ═══════════════════════════════════════════════════════════════
#  유틸 함수
# ═══════════════════════════════════════════════════════════════

def make_rounded_image(size, radius, color):
    """PIL로 둥근 사각형 이미지 생성 (배경용)"""
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([0, 0, size[0]-1, size[1]-1], radius=radius, fill=color)
    return img


def hex_to_rgb(hex_color):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


# ═══════════════════════════════════════════════════════════════
#  커스텀 위젯
# ═══════════════════════════════════════════════════════════════

class TossButton(tk.Canvas):
    """토스 스타일 버튼 (파란 배경, 흰 텍스트 / 회색 배경, 검정 텍스트)"""
    def __init__(self, master, text, command=None, style="primary",
                 width=200, height=52, **kw):
        super().__init__(master, width=width, height=height,
                         highlightthickness=0, bd=0,
                         bg=master.cget("bg"), **kw)
        self._text = text
        self._command = command
        self._style = style
        self._width = width
        self._height = height
        self._pressed = False

        if style == "primary":
            self._bg_normal = T["blue"]
            self._bg_hover  = T["blue_dark"]
            self._bg_press  = "#1456C8"
            self._fg        = "#FFFFFF"
        elif style == "secondary":
            self._bg_normal = T["surface_gray"]
            self._bg_hover  = "#E8EAED"
            self._bg_press  = "#DDE0E4"
            self._fg        = T["text_primary"]
        elif style == "ghost":
            self._bg_normal = T["surface"]
            self._bg_hover  = T["blue_light"]
            self._bg_press  = T["blue_light"]
            self._fg        = T["blue"]

        self._draw(self._bg_normal)

        self.bind("<Enter>",        self._on_enter)
        self.bind("<Leave>",        self._on_leave)
        self.bind("<ButtonPress-1>",   self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    def _draw(self, bg_color):
        self.delete("all")
        r = hex_to_rgb(bg_color)
        # 둥근 사각형
        self._draw_rrect(0, 0, self._width, self._height, 12, bg_color)
        # 텍스트
        self.create_text(self._width // 2, self._height // 2,
                         text=self._text,
                         fill=self._fg,
                         font=("Malgun Gothic", 14, "bold"))

    def _draw_rrect(self, x1, y1, x2, y2, r, color):
        """tkinter Canvas에 둥근 사각형 그리기"""
        self.create_arc(x1, y1, x1+2*r, y1+2*r, start=90,  extent=90,  fill=color, outline=color)
        self.create_arc(x2-2*r, y1, x2, y1+2*r, start=0,   extent=90,  fill=color, outline=color)
        self.create_arc(x1, y2-2*r, x1+2*r, y2, start=180, extent=90,  fill=color, outline=color)
        self.create_arc(x2-2*r, y2-2*r, x2, y2, start=270, extent=90,  fill=color, outline=color)
        self.create_rectangle(x1+r, y1, x2-r, y2, fill=color, outline=color)
        self.create_rectangle(x1, y1+r, x2, y2-r, fill=color, outline=color)

    def _on_enter(self, e):
        self._draw(self._bg_hover)
        self.config(cursor="hand2")

    def _on_leave(self, e):
        self._draw(self._bg_normal)
        self.config(cursor="")

    def _on_press(self, e):
        self._draw(self._bg_press)

    def _on_release(self, e):
        self._draw(self._bg_hover)
        if self._command:
            self._command()

    def configure_text(self, text):
        self._text = text
        self._draw(self._bg_normal)


class TossToggle(tk.Canvas):
    """토스 스타일 토글 스위치"""
    def __init__(self, master, variable, command=None, **kw):
        super().__init__(master, width=51, height=31,
                         highlightthickness=0, bd=0,
                         bg=master.cget("bg"), **kw)
        self._var = variable
        self._command = command
        self._draw()
        self.bind("<Button-1>", self._toggle)
        self.bind("<Enter>", lambda e: self.config(cursor="hand2"))
        self.bind("<Leave>", lambda e: self.config(cursor=""))

    def _draw(self):
        self.delete("all")
        on = bool(self._var.get())
        track_color = T["blue"] if on else "#C5CBD2"
        # 트랙
        self._rrect(0, 2, 51, 29, 13, track_color)
        # 썸
        thumb_x = 33 if on else 5
        self.create_oval(thumb_x, 5, thumb_x + 21, 26,
                         fill="white", outline="white")

    def _rrect(self, x1, y1, x2, y2, r, color):
        self.create_arc(x1, y1, x1+2*r, y1+2*r, start=90,  extent=90,  fill=color, outline=color)
        self.create_arc(x2-2*r, y1, x2, y1+2*r, start=0,   extent=90,  fill=color, outline=color)
        self.create_arc(x1, y2-2*r, x1+2*r, y2, start=180, extent=90,  fill=color, outline=color)
        self.create_arc(x2-2*r, y2-2*r, x2, y2, start=270, extent=90,  fill=color, outline=color)
        self.create_rectangle(x1+r, y1, x2-r, y2, fill=color, outline=color)
        self.create_rectangle(x1, y1+r, x2, y2-r, fill=color, outline=color)

    def _toggle(self, e):
        self._var.set(not self._var.get())
        self._draw()
        if self._command:
            self._command()


class TossEntry(tk.Frame):
    """토스 스타일 입력 필드 (라벨 + 텍스트필드)"""
    def __init__(self, master, placeholder="", **kw):
        super().__init__(master, bg=T["surface"], **kw)
        self._placeholder = placeholder
        self._active = False

        self._border_frame = tk.Frame(self, bg=T["border"], padx=1, pady=1)
        self._border_frame.pack(fill="x")

        inner = tk.Frame(self._border_frame, bg=T["surface"], padx=14, pady=12)
        inner.pack(fill="x")

        self.entry = tk.Entry(
            inner,
            bg=T["surface"],
            fg=T["text_primary"],
            insertbackground=T["blue"],
            relief="flat",
            bd=0,
            font=("Malgun Gothic", 12),
        )
        self.entry.pack(fill="x")
        self.entry.bind("<FocusIn>",  self._on_focus)
        self.entry.bind("<FocusOut>", self._on_blur)

        self._set_placeholder()

    def _set_placeholder(self):
        if not self.entry.get():
            self.entry.insert(0, self._placeholder)
            self.entry.config(fg=T["text_tertiary"])

    def _on_focus(self, e):
        if self.entry.get() == self._placeholder:
            self.entry.delete(0, "end")
            self.entry.config(fg=T["text_primary"])
        self._border_frame.config(bg=T["blue"])

    def _on_blur(self, e):
        if not self.entry.get():
            self._set_placeholder()
        self._border_frame.config(bg=T["border"])

    def get(self):
        val = self.entry.get()
        return "" if val == self._placeholder else val

    def set(self, value):
        self.entry.delete(0, "end")
        self.entry.insert(0, value)
        self.entry.config(fg=T["text_primary"])


class TossCard(tk.Frame):
    """토스 스타일 카드"""
    def __init__(self, master, **kw):
        super().__init__(
            master,
            bg=T["surface"],
            relief="flat",
            bd=0,
            **kw
        )


class LogArea(tk.Frame):
    """로그 출력 영역"""
    def __init__(self, master, **kw):
        super().__init__(master, bg=T["surface"], **kw)

        self.text = tk.Text(
            self,
            bg=T["surface"],
            fg=T["text_secondary"],
            relief="flat",
            bd=0,
            font=("Consolas", 10),
            state="disabled",
            wrap="word",
            padx=16,
            pady=12,
            cursor="arrow",
            selectbackground=T["blue_light"],
        )
        self.text.pack(side="left", fill="both", expand=True)

        sb = tk.Scrollbar(self, command=self.text.yview,
                          bg=T["surface_gray"], troughcolor=T["surface_gray"],
                          relief="flat", bd=0, width=6)
        sb.pack(side="right", fill="y")
        self.text.config(yscrollcommand=sb.set)

        # 태그 색상
        self.text.tag_config("info",    foreground=T["text_secondary"])
        self.text.tag_config("success", foreground=T["success"])
        self.text.tag_config("warning", foreground=T["warning"])
        self.text.tag_config("error",   foreground=T["error"])
        self.text.tag_config("title",   foreground=T["text_primary"],
                             font=("Malgun Gothic", 10, "bold"))
        self.text.tag_config("dim",     foreground=T["text_tertiary"])
        self.text.tag_config("blue",    foreground=T["blue"])

    def append(self, msg, tag="info"):
        self.text.config(state="normal")
        self.text.insert("end", msg + "\n", tag)
        self.text.see("end")
        self.text.config(state="disabled")

    def clear(self):
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        self.text.config(state="disabled")


# ═══════════════════════════════════════════════════════════════
#  메인 앱
# ═══════════════════════════════════════════════════════════════

class FlacOrganizerApp(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("FLAC 앨범 정리")
        self.geometry("720x820")
        self.resizable(True, True)
        self.minsize(640, 700)
        self.configure(bg=T["bg"])
        self.iconbitmap('music.ico')  # 아이콘 파일이 있는 경우 설정

        # 윈도우 중앙 배치
        self.update_idletasks()
        x = (self.winfo_screenwidth()  - 720) // 2
        y = (self.winfo_screenheight() - 820) // 2
        self.geometry(f"720x820+{x}+{y}")

        # 상태 변수
        self.folder_path  = tk.StringVar()
        self.cover_path   = tk.StringVar()
        self.album_name   = tk.StringVar()
        self.use_cover    = tk.BooleanVar(value=True)
        self.use_lyrics   = tk.BooleanVar(value=True)
        self._running     = False
        self._cover_photo = None   # PhotoImage 레퍼런스 유지용

        self._build_ui()
        self._check_deps()

    # ── 의존성 확인 ──────────────────────────────────────────
    def _check_deps(self):
        if not HAS_MUTAGEN:
            self._show_dep_warning("mutagen", "pip install mutagen")
        if not HAS_SYNCEDLYRICS:
            self.use_lyrics.set(False)

    def _show_dep_warning(self, pkg, cmd):
        self.log.append(f"⚠  {pkg} 미설치 → {cmd}", "warning")

    # ── UI 구성 ──────────────────────────────────────────────
    def _build_ui(self):
        # 스크롤 가능한 메인 컨테이너
        outer = tk.Frame(self, bg=T["bg"])
        outer.pack(fill="both", expand=True)

        canvas = tk.Canvas(outer, bg=T["bg"], highlightthickness=0, bd=0)
        vsb    = tk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)

        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        self._scroll_frame = tk.Frame(canvas, bg=T["bg"])
        self._scroll_win   = canvas.create_window((0, 0), window=self._scroll_frame,
                                                   anchor="nw")

        self._scroll_frame.bind("<Configure>", lambda e: (
            canvas.configure(scrollregion=canvas.bbox("all")),
        ))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(
            self._scroll_win, width=e.width))
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(
            int(-1 * (e.delta / 120)), "units"))

        root = self._scroll_frame
        pad  = 24

        # ── 헤더 ────────────────────────────────────────────
        header = tk.Frame(root, bg=T["bg"])
        header.pack(fill="x", padx=pad, pady=(32, 8))

        tk.Label(header, text="🎵  FLAC 앨범 정리",
                 bg=T["bg"], fg=T["text_primary"],
                 font=("Malgun Gothic", 22, "bold")).pack(anchor="w")
        tk.Label(header, text="FLAC 파일의 태그·가사·커버를 한 번에 정리해요",
                 bg=T["bg"], fg=T["text_tertiary"],
                 font=("Malgun Gothic", 11)).pack(anchor="w", pady=(4, 0))

        def section(parent, title):
            f = TossCard(parent)
            f.pack(fill="x", padx=pad, pady=(0, 12))
            tk.Label(f, text=title,
                     bg=T["surface"], fg=T["text_primary"],
                     font=("Malgun Gothic", 13, "bold")).pack(
                         anchor="w", padx=20, pady=(20, 12))
            return f

        def divider(parent):
            tk.Frame(parent, bg=T["divider"], height=1).pack(fill="x", padx=20)

        # ── 섹션 1: 음악 폴더 ─────────────────────────────
        s1 = section(root, "음악 폴더")
        divider(s1)

        row1 = tk.Frame(s1, bg=T["surface"])
        row1.pack(fill="x", padx=20, pady=12)

        self._folder_entry = TossEntry(row1, placeholder="폴더를 선택하거나 경로를 직접 입력하세요")
        self._folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self._folder_entry.entry.config(textvariable=self.folder_path)

        TossButton(row1, "폴더 선택", command=self._pick_folder,
                   style="secondary", width=100, height=46).pack(side="right")

        tk.Frame(s1, bg=T["surface"], height=8).pack()

        # ── 섹션 2: 앨범 정보 ─────────────────────────────
        s2 = section(root, "앨범 정보")
        divider(s2)

        af = tk.Frame(s2, bg=T["surface"])
        af.pack(fill="x", padx=20, pady=12)
        tk.Label(af, text="앨범명", bg=T["surface"],
                 fg=T["text_secondary"], font=("Malgun Gothic", 11)).pack(anchor="w", pady=(0, 4))
        self._album_entry = TossEntry(af, placeholder="예) すずめの戸締まり OST")
        self._album_entry.pack(fill="x")
        self._album_entry.entry.config(textvariable=self.album_name)

        tk.Frame(s2, bg=T["surface"], height=8).pack()

        # ── 섹션 3: 앨범 커버 ─────────────────────────────
        s3 = section(root, "앨범 커버")
        divider(s3)

        # 토글 행
        t3 = tk.Frame(s3, bg=T["surface"])
        t3.pack(fill="x", padx=20, pady=(12, 0))
        tk.Label(t3, text="커버 이미지 삽입",
                 bg=T["surface"], fg=T["text_primary"],
                 font=("Malgun Gothic", 12)).pack(side="left")
        TossToggle(t3, self.use_cover, command=self._toggle_cover).pack(
            side="right")

        # 커버 선택 영역 (토글 ON일 때만 활성)
        self._cover_frame = tk.Frame(s3, bg=T["surface"])
        self._cover_frame.pack(fill="x", padx=20, pady=12)

        row_c = tk.Frame(self._cover_frame, bg=T["surface"])
        row_c.pack(fill="x")

        self._cover_entry = TossEntry(row_c, placeholder="이미지 파일을 선택하거나 경로를 입력하세요")
        self._cover_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self._cover_entry.entry.config(textvariable=self.cover_path)
        self.cover_path.trace_add("write", self._update_cover_preview)

        TossButton(row_c, "이미지 선택", command=self._pick_cover,
                   style="secondary", width=100, height=46).pack(side="right")

        # 커버 미리보기
        self._preview_frame = tk.Frame(self._cover_frame, bg=T["surface"])
        self._preview_frame.pack(fill="x", pady=(12, 0))
        self._preview_label = tk.Label(self._preview_frame,
                                       bg=T["surface_gray"],
                                       width=80, height=4,
                                       fg=T["text_tertiary"],
                                       font=("Malgun Gothic", 10))
        # 미리보기는 이미지 선택 후 표시

        tk.Frame(s3, bg=T["surface"], height=4).pack()

        # ── 섹션 4: 가사 ──────────────────────────────────
        s4 = section(root, "가사 자동 삽입")
        divider(s4)

        t4 = tk.Frame(s4, bg=T["surface"])
        t4.pack(fill="x", padx=20, pady=12)
        lyr_left = tk.Frame(t4, bg=T["surface"])
        lyr_left.pack(side="left", fill="x", expand=True)
        tk.Label(lyr_left, text="싱크드 가사 자동 검색",
                 bg=T["surface"], fg=T["text_primary"],
                 font=("Malgun Gothic", 12)).pack(anchor="w")
        lyr_note = "Lrclib · NetEase · Megalobiz 순으로 검색해요" if HAS_SYNCEDLYRICS \
                   else "syncedlyrics 미설치 — 기능 사용 불가"
        tk.Label(lyr_left, text=lyr_note,
                 bg=T["surface"], fg=T["text_tertiary"],
                 font=("Malgun Gothic", 10)).pack(anchor="w", pady=(2, 0))
        TossToggle(t4, self.use_lyrics).pack(side="right")

        if not HAS_SYNCEDLYRICS:
            self.use_lyrics.set(False)

        tk.Frame(s4, bg=T["surface"], height=8).pack()

        # ── 실행 버튼 ─────────────────────────────────────
        btn_frame = tk.Frame(root, bg=T["bg"])
        btn_frame.pack(fill="x", padx=pad, pady=(4, 0))

        self._run_btn = TossButton(
            btn_frame, "정리 시작하기",
            command=self._start_or_stop,
            style="primary", width=672, height=56,
        )
        self._run_btn.pack(fill="x")

        # ── 로그 영역 ─────────────────────────────────────
        log_card = TossCard(root)
        log_card.pack(fill="x", padx=pad, pady=(12, 24))

        log_header = tk.Frame(log_card, bg=T["surface"])
        log_header.pack(fill="x", padx=20, pady=(16, 0))
        tk.Label(log_header, text="진행 상황",
                 bg=T["surface"], fg=T["text_primary"],
                 font=("Malgun Gothic", 12, "bold")).pack(side="left")
        TossButton(log_header, "지우기", command=lambda: self.log.clear(),
                   style="ghost", width=60, height=30).pack(side="right")

        tk.Frame(log_card, bg=T["divider"], height=1).pack(
            fill="x", padx=20, pady=(8, 0))

        self.log = LogArea(log_card, height=14)
        self.log.pack(fill="both", expand=True, padx=0, pady=(0, 12))

        self.log.append("준비됐어요. 설정을 입력하고 시작해주세요.", "dim")

    # ── 토글 콜백 ────────────────────────────────────────────
    def _toggle_cover(self):
        state = "normal" if self.use_cover.get() else "disabled"
        for child in self._cover_frame.winfo_children():
            self._set_state_recursive(child, state)

    def _set_state_recursive(self, widget, state):
        try:
            widget.config(state=state)
        except tk.TclError:
            pass
        for child in widget.winfo_children():
            self._set_state_recursive(child, state)

    # ── 파일 다이얼로그 ──────────────────────────────────────
    def _pick_folder(self):
        path = filedialog.askdirectory(title="음악 폴더 선택")
        if path:
            self.folder_path.set(path)
            # 폴더명으로 앨범명 자동완성 (비어있을 때)
            if not self.album_name.get():
                self.album_name.set(os.path.basename(path))

    def _pick_cover(self):
        path = filedialog.askopenfilename(
            title="앨범 커버 이미지 선택",
            filetypes=[("이미지 파일", "*.jpg *.jpeg *.png *.webp"),
                       ("모든 파일", "*.*")]
        )
        if path:
            self.cover_path.set(path)

    # ── 커버 미리보기 ─────────────────────────────────────────
    def _update_cover_preview(self, *_):
        path = self.cover_path.get()
        if not path or not os.path.exists(path):
            self._preview_label.pack_forget()
            return
        try:
            img = Image.open(path)
            img.thumbnail((80, 80), Image.LANCZOS)

            # 둥근 마스크
            mask = Image.new("L", img.size, 0)
            draw = ImageDraw.Draw(mask)
            draw.rounded_rectangle([0, 0, img.size[0]-1, img.size[1]-1],
                                   radius=8, fill=255)
            img.putalpha(mask)

            self._cover_photo = ImageTk.PhotoImage(img)
            self._preview_label.config(
                image=self._cover_photo, text="", width=80, height=80,
                bg=T["surface"])
            self._preview_label.pack(side="left", pady=(0, 4))
        except Exception:
            pass

    # ── 실행 / 중지 ──────────────────────────────────────────
    def _start_or_stop(self):
        if self._running:
            self._running = False
            self._run_btn.configure_text("정리 시작하기")
            return
        self._run()

    def _run(self):
        folder = self.folder_path.get().strip()
        album  = self.album_name.get().strip()

        if not folder:
            self.log.append("⚠  폴더를 선택해주세요.", "warning"); return
        if not os.path.isdir(folder):
            self.log.append("⚠  폴더를 찾을 수 없어요.", "warning"); return
        if not album:
            self.log.append("⚠  앨범명을 입력해주세요.", "warning"); return
        if self.use_cover.get():
            cp = self.cover_path.get().strip()
            if not cp:
                self.log.append("⚠  커버 이미지를 선택해주세요.", "warning"); return
            if not os.path.exists(cp):
                self.log.append("⚠  커버 이미지 파일을 찾을 수 없어요.", "warning"); return
        if not HAS_MUTAGEN:
            self.log.append("❌  mutagen 라이브러리가 필요해요: pip install mutagen", "error")
            return

        self._running = True
        self._run_btn.configure_text("⏹  중지")
        self.log.clear()
        self.log.append(f"▶  시작: {os.path.basename(folder)}", "title")

        t = threading.Thread(target=self._process, daemon=True)
        t.start()

    def _process(self):
        folder     = self.folder_path.get().strip()
        album      = self.album_name.get().strip()
        use_cover  = self.use_cover.get()
        use_lyrics = self.use_lyrics.get()
        cover_path = self.cover_path.get().strip() if use_cover else None

        img_data   = None
        cover_mime = None
        if use_cover:
            with open(cover_path, "rb") as f:
                img_data = f.read()
            cover_mime = "image/jpeg" if cover_path.lower().endswith(
                (".jpg", ".jpeg")) else "image/png"

        flac_files = sorted(
            f for f in os.listdir(folder) if f.lower().endswith(".flac")
        )
        if not flac_files:
            self._ui(lambda: self.log.append("⚠  FLAC 파일이 없어요.", "warning"))
            self._finish()
            return

        # 기존 커버 감지
        overwrite_cover = True
        if use_cover:
            files_with_cover = []
            for fn in flac_files:
                try:
                    a = FLAC(os.path.join(folder, fn))
                    if a.pictures:
                        files_with_cover.append(fn)
                except Exception:
                    pass

            if files_with_cover:
                msg = (f"⚠  커버 이미지가 이미 있는 파일 {len(files_with_cover)}개를 발견했어요:\n"
                       + "\n".join(f"   • {n}" for n in files_with_cover)
                       + "\n→ 기존 커버를 덮어씁니다.")
                self._ui(lambda m=msg: self.log.append(m, "warning"))

        total   = len(flac_files)
        success = 0

        for i, filename in enumerate(flac_files, 1):
            if not self._running:
                self._ui(lambda: self.log.append("⏹  중단됐어요.", "warning"))
                break

            old_path = os.path.join(folder, filename)
            try:
                # 파일명 정리 (광고 문구 제거)
                clean_name = re.sub(r'\s*「[^」]*」', '', filename)
                new_path   = os.path.join(folder, clean_name)
                if old_path != new_path:
                    os.rename(old_path, new_path)
                    file_path = new_path
                else:
                    file_path = old_path

                audio      = FLAC(file_path)
                pure_title = re.sub(r'^\d+\.\s*', '', clean_name).replace(".flac", "")
                artist     = audio.get("artist", ["Unknown"])[0]

                self._ui(lambda t=pure_title, idx=i, tot=total:
                         self.log.append(f"[{idx}/{tot}]  {t}", "blue"))

                audio["title"] = pure_title
                audio["album"] = album
                audio.pop("comment",     None)
                audio.pop("description", None)

                # 가사
                if use_lyrics and HAS_SYNCEDLYRICS:
                    try:
                        lrc = syncedlyrics.search(
                            f"{artist} {pure_title}",
                            providers_order=["Lrclib", "NetEase", "Megalobiz", "Genius"],
                        )
                        if lrc:
                            audio["lyrics"] = lrc
                            self._ui(lambda: self.log.append("   ✓ 가사 삽입", "success"))
                        else:
                            self._ui(lambda: self.log.append("   — 가사 없음", "dim"))
                    except Exception:
                        self._ui(lambda: self.log.append("   — 가사 검색 실패", "dim"))

                # 커버
                if use_cover:
                    audio.clear_pictures()
                    pic      = Picture()
                    pic.data = img_data
                    pic.type = 3
                    pic.mime = cover_mime
                    audio.add_picture(pic)
                    self._ui(lambda: self.log.append("   ✓ 커버 삽입", "success"))

                audio.save()
                success += 1

            except Exception as e:
                err = str(e)
                self._ui(lambda e=err: self.log.append(f"   ✗ 오류: {e}", "error"))

        done_msg = f"\n✅  완료 — {success}/{total}개 처리됐어요."
        self._ui(lambda m=done_msg: self.log.append(m, "success"))
        self._finish()

    def _ui(self, fn):
        """메인 스레드에서 UI 업데이트"""
        self.after(0, fn)

    def _finish(self):
        self._running = False
        self._ui(lambda: self._run_btn.configure_text("정리 시작하기"))


# ═══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    app = FlacOrganizerApp()
    app.mainloop()