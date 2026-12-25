"""Fallback ASCII eye for terminals without GPU / OpenGL.

Dipakai otomatis di Termux, SSH, server headless, atau saat dependensi visual
(numpy/scipy/Pillow/pygame/moderngl) tidak tersedia. Murni teks + ANSI via Rich.

State yang didukung sama dengan companion GPU:
    open, left, right, blink, closed, crack, shatter, scan
"""
from __future__ import annotations

import time

from rich.live import Live
from rich.text import Text

# core 13 kolom (nanti di-center ke 17 kolom di dalam kotak)
_CORES: dict[str, str] = {
    "open": "░▒▓█  ◉  █▓▒░",
    "left": "░▒▓█ ◉   █▓▒░",
    "right": "░▒▓█   ◉ █▓▒░",
    "scan": "░▒▓█  ◉  █▓▒░",
    "blink": "░▒▓█  ━  █▓▒░",
    "closed": "░▒▓█▁▁▁▁▁█▓▒░",
    "crack": "░▒▓█✦ ◉ ✦█▓▒░",
    "shatter": "░▒ ╲ ◉ ╱ ▒░",
}

_WIDTH = 17  # lebar dalam kotak

# warna per state: (border, body, pupil)
_STYLES: dict[str, tuple[str, str, str]] = {
    "open": ("cyan", "bright_cyan", "bold white"),
    "left": ("cyan", "bright_cyan", "bold white"),
    "right": ("cyan", "bright_cyan", "bold white"),
    "scan": ("cyan", "bright_cyan", "bold white"),
    "blink": ("cyan", "cyan", "bold white"),
    "closed": ("bright_black", "bright_black", "bright_black"),
    "crack": ("yellow", "yellow", "bold red"),
    "shatter": ("magenta", "red", "bold red"),
}

_TOP = "╭" + "─" * (_WIDTH + 2) + "╮"
_BOTTOM = "╰" + "─" * (_WIDTH + 2) + "╯"


def eye_lines(mode: str = "open") -> list[Text]:
    """Tiga baris Text (kotak + isi) untuk ditempel di header/banner."""
    mode = mode if mode in _CORES else "open"
    border, body, pupil = _STYLES[mode]
    core = _CORES[mode].center(_WIDTH)

    top = Text(_TOP, style=border)
    bottom = Text(_BOTTOM, style=border)

    mid = Text()
    mid.append("│ ", style=border)
    # pecah core supaya pupil (◉ / ━ / ✦ / ✕ / ╲ ╱) dapat warna sendiri
    for ch in core:
        if ch in "◉━✦╳":
            mid.append(ch, style=pupil)
        else:
            mid.append(ch, style=body)
    mid.append(" │", style=border)
    return [top, mid, bottom]


def eye_text(mode: str = "open") -> Text:
    """Satu blok Text multi-baris (gabungan 3 baris)."""
    lines = eye_lines(mode)
    out = Text()
    for i, ln in enumerate(lines):
        out.append_text(ln)
        if i != len(lines) - 1:
            out.append("\n")
    return out


def eye_panel(mode: str = "open", caption: str | None = None) -> Text:
    """Kotak eye + caption opsional di bawahnya."""
    block = eye_text(mode)
    if caption:
        block.append("\n")
        block.append(caption, style="dim")
    return block


_SPLASH_SEQ = (
    ("closed", 0.16),
    ("blink", 0.07),
    ("open", 0.16),
    ("left", 0.08),
    ("open", 0.08),
    ("right", 0.08),
    ("open", 0.12),
    ("crack", 0.07),
    ("shatter", 0.10),
    ("open", 0.14),
)


def splash(console, enabled: bool = True) -> None:
    """Animasi mata buka-kedip singkat (~0.9 detik). Aman dipanggil kapan saja."""
    if not enabled or not console.is_terminal:
        return
    try:
        with Live(console=console, transient=True, refresh_per_second=30) as live:
            for mode, dur in _SPLASH_SEQ:
                live.update(eye_text(mode))
                time.sleep(dur)
    except Exception:
        # animasi gagal bukan alasan bikin tool berhenti
        pass


def boot_line(mode: str = "open") -> str:
    """Satu baris ringkas buat status/help."""
    core = _CORES.get(mode, _CORES["open"]).strip()
    return f"({core})"


def mode_for_state(state: str) -> str:
    """Map state EyeBridge ke frame ASCII."""
    return {
        "boot": "open",
        "breathe": "open",
        "idle": "open",
        "scan": "left",
        "connect": "scan",
        "fracture": "crack",
        "shatter": "shatter",
        "crimson": "crack",
        "glitch": "crack",
        "closed": "closed",
        "shutdown": "closed",
    }.get(state, "open")
