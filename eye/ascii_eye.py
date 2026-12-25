"""Fallback ASCII eye for terminals without GPU / OpenGL.

Dipakai otomatis di Termux, SSH, server headless, atau saat dependensi visual
(numpy/scipy/Pillow/pygame/moderngl) tidak tersedia. Murni teks + ANSI via Rich.

Bentuknya eye 3D prosedural: sklera bercahaya, iris berlapis, pupil, specular
highlight, kelopak berkedip, retakan kaca, shard pecahan, mode crimson/glitch.
State yang didukung: open, scan, crack, shatter, crimson, glitch, closed.
"""
from __future__ import annotations

import math
import time

from rich.live import Live
from rich.text import Text

W = 44
H = 9
_RAMP = " .:-=+*#%@"

# posisi & arah crack (sudut, jitter, panjang relatif)
_CRACKS = (
    (0.22, 0.10, 1.00),
    (0.95, -0.16, 0.72),
    (1.62, 0.14, 0.88),
    (2.28, -0.08, 0.64),
    (3.02, 0.16, 0.95),
    (3.72, -0.12, 0.70),
    (4.40, 0.10, 0.84),
    (5.12, -0.18, 0.60),
    (5.75, 0.12, 0.76),
)
_SHARDS = (
    (0.35, 1.00, "*"), (0.85, 0.82, "+"), (1.35, 1.05, "x"),
    (1.90, 0.70, "*"), (2.40, 0.95, "+"), (2.95, 1.08, "x"),
    (3.50, 0.80, "*"), (4.05, 0.98, "+"), (4.60, 1.04, "x"),
    (5.15, 0.74, "*"), (5.70, 0.92, "+"), (6.20, 0.86, "x"),
)

_PAL = {
    "ice": {
        "sclera_lo": (12, 28, 52),
        "sclera_hi": (228, 248, 255),
        "iris_lo": (8, 80, 130),
        "iris_hi": (120, 232, 255),
        "pupil": (2, 4, 10),
        "rim": (200, 248, 255),
        "crack": (255, 238, 175),
        "shard": (190, 245, 255),
        "lid": (95, 140, 185),
    },
    "crimson": {
        "sclera_lo": (45, 6, 12),
        "sclera_hi": (255, 216, 196),
        "iris_lo": (120, 12, 8),
        "iris_hi": (255, 120, 62),
        "pupil": (8, 0, 0),
        "rim": (255, 190, 150),
        "crack": (255, 130, 80),
        "shard": (255, 160, 100),
        "lid": (170, 58, 48),
    },
}


def _mix(lo: tuple[int, int, int], hi: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return (
        int(lo[0] + (hi[0] - lo[0]) * t),
        int(lo[1] + (hi[1] - lo[1]) * t),
        int(lo[2] + (hi[2] - lo[2]) * t),
    )


def _style(rgb: tuple[int, int, int], bold: bool = False) -> str:
    r, g, b = rgb
    return f"{'bold ' if bold else ''}rgb({r},{g},{b})"


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _crack_field(x: float, y: float, amount: float) -> float:
    """Kedekatan sel ke jaringan retakan; 0 = jauh, >=1 = kena."""
    if amount <= 0.02:
        return 0.0
    best = 0.0
    for ang, jitter, rel in _CRACKS:
        length = 17.0 * amount * rel
        steps = max(2, int(length / 1.6))
        ca, sa = math.cos(ang), math.sin(ang)
        for i in range(1, steps + 1):
            r = (i / steps) * length
            wob = math.sin(r * 0.55 + jitter * 9.0) * 1.35
            px = ca * r - sa * wob
            py = sa * r + ca * wob
            d = math.hypot(x - px, y - py)
            if d < 1.05:
                # bekas retakan lebih terang di dekat pusat
                val = (1.05 - d) / 1.05 * (0.55 + 0.45 * (1.0 - i / steps))
                if val > best:
                    best = val
    return best


def _shard_field(x: float, y: float, phase: float) -> tuple[float, str | None]:
    """Pecahan kaca yang menyebar; phase 0..1."""
    if phase <= 0.0:
        return 0.0, None
    best, ch = 0.0, None
    for ang, rel, sym in _SHARDS:
        r = 5.0 + (5.0 + 19.0 * rel) * phase
        px = math.cos(ang) * r
        py = math.sin(ang) * r * 0.62
        d = math.hypot(x - px, y - py)
        if d < 1.35:
            val = (1.35 - d) / 1.35 * (1.0 - phase * 0.35)
            if val > best:
                best, ch = val, sym
    return best, ch


def _render(state: str = "open", t: float = 0.0, progress: float | None = None) -> list[Text]:
    state = state if isinstance(state, str) else "open"
    state = state.lower()

    pal_name = "crimson" if state in ("crimson", "glitch") else "ice"
    pal = _PAL[pal_name]

    # default pose
    openness = 1.0
    look_x, look_y = 0.0, 0.0
    crack = 0.0
    shard_phase = 0.0
    closing = False
    glitch = state == "glitch"

    if state in ("open", "breathe", "idle", "boot"):
        # saccade halus + kedip alami tiap ~3.2 detik
        look_x = 0.32 * math.sin(t * 0.95) + 0.16 * math.sin(t * 2.35 + 1.2)
        look_y = 0.16 * math.sin(t * 1.25 + 0.4)
        blink_phase = t % 3.2
        if blink_phase > 3.02:
            k = (blink_phase - 3.02) / 0.18
            openness = 0.06 + 0.94 * abs(k - 0.5) * 2.0
    elif state in ("scan", "connect"):
        look_x = 0.78 * math.sin(t * 3.4)
        look_y = 0.18 * math.sin(t * 2.1 + 0.6)
        look_x = max(-0.85, min(0.85, look_x))
    elif state in ("crack", "fracture"):
        p = 0.55 if progress is None else _clamp(float(progress))
        crack = 0.12 + 0.88 * p
        look_x = 0.12 * math.sin(t * 1.4)
        look_y = 0.08 * math.sin(t * 1.9 + 0.3)
    elif state == "shatter":
        p = 0.75 if progress is None else _clamp(float(progress))
        crack = 1.0
        shard_phase = max(0.12, p)
    elif state == "crimson":
        crack = 0.16
        look_x = 0.14 * math.sin(t * 10.0)
        look_y = 0.10 * math.sin(t * 13.0 + 0.7)
        openness = 0.92 + 0.05 * math.sin(t * 6.0)
    elif state == "glitch":
        crack = 0.22
        look_x = 0.10 * math.sin(t * 18.0)
        look_y = 0.0
    elif state in ("closed", "shutdown"):
        closing = True
        openness = 0.0

    # geometry (satuan lebar karakter; tinggi baris = 2 unit)
    cx_col = (W - 1) / 2.0
    cy_row = (H - 1) / 2.0
    A = 17.0
    B = 7.6

    iris_x = look_x * 6.2
    iris_y = look_y * 4.2
    iris_r = 5.35
    pupil_r = 2.15 + (0.55 if state in ("scan", "connect") else 0.0)

    # glitch band per baris
    glitch_rows: dict[int, int] = {}
    if glitch:
        tick = int(t * 14.0)
        for row in range(H):
            h = (row * 2654435761 + tick * 40503) & 0xFFFFFFFF
            if (h >> 16) % 5 == 0:
                glitch_rows[row] = ((h >> 8) % 5) - 2

    rows: list[Text] = []
    for row in range(H):
        y = (row - cy_row) * 2.0
        shift = glitch_rows.get(row, 0)
        text = Text()
        for col in range(W):
            x = (col - cx_col) - shift

            # di luar bidang mata
            half_h = 0.0
            if not closing and abs(x) < A:
                half_h = B * math.sqrt(max(0.0, 1.0 - (x / A) ** 2)) * openness

            inside = (not closing) and abs(x) < A and abs(y) <= half_h
            char = " "
            style = None

            if closing:
                # kelopak menutup: garis lengkung lembut
                lid_y = 1.15 * (1.0 - 0.55 * (x / A) ** 2) if abs(x) < A else 99.0
                d = abs(y - lid_y)
                if abs(x) < A - 0.5 and d < 1.25:
                    v = (1.25 - d) / 1.25
                    idx = max(1, min(len(_RAMP) - 1, int(1 + v * 7)))
                    char = "=" if idx >= 5 else "-"
                    lit = 0.25 + 0.45 * v * (1.0 - 0.6 * (x / A) ** 2)
                    style = _style(_mix(pal["sclera_lo"], pal["lid"], lit))
                # bulu mata kecil di ujung
                if abs(x) > A - 2.0 and abs(x) < A + 0.6 and abs(y) < 1.4:
                    char = "."
                    style = _style(_mix(pal["sclera_lo"], pal["lid"], 0.35))

            elif inside:
                # sklera: bercahaya di tengah, gelap di sudut & kelopak
                nx, ny = x / A, y / max(half_h, 0.1)
                sclera = 0.28 + 0.62 * math.sqrt(max(0.0, 1.0 - nx * nx))
                sclera *= 0.70 + 0.30 * (1.0 - min(1.0, abs(ny)))
                sclera -= 0.20 * (abs(ny) ** 3)
                # bayangan kelopak atas
                if y > 0:
                    sclera -= 0.10 * (abs(ny) ** 2)

                dx, dy = x - iris_x, y - iris_y
                d = math.hypot(dx, dy)
                bright = _clamp(sclera)
                rgb = _mix(pal["sclera_lo"], pal["sclera_hi"], bright)

                if d <= iris_r:
                    # iris berlapis dengan rim bercahaya
                    rd = d / iris_r
                    ring = 0.52 + 0.16 * math.sin(d * 2.6 + 0.7) + 0.26 * rd * rd
                    if rd > 0.86:
                        ring = min(1.0, ring + 0.35 * (rd - 0.86) / 0.14)
                    iris_b = _clamp(ring)
                    rgb = _mix(pal["iris_lo"], pal["iris_hi"], iris_b)
                    char = _RAMP[min(len(_RAMP) - 1, max(1, int(iris_b * (len(_RAMP) - 1))))]
                    style = _style(rgb, bold=iris_b > 0.72)

                    if d <= pupil_r:
                        # pupil gelap + celah vertikal
                        char = "@"
                        style = _style(pal["pupil"])
                        rgb = pal["pupil"]
                else:
                    idx = min(len(_RAMP) - 1, max(1, int(bright * (len(_RAMP) - 1))))
                    char = _RAMP[idx]
                    style = _style(rgb)

                # specular highlight (kiri atas pupil)
                hd = math.hypot(x - (iris_x - 2.0), y - (iris_y + 2.3))
                if hd < 1.15 and dy < 0:
                    char = "*"
                    rgb = (255, 255, 255)
                    style = _style(rgb, bold=True)

                # scanline mode scan
                if state in ("scan", "connect") and abs(y - 0.0) < 0.9 and d > pupil_r:
                    if (col + int(t * 22)) % 6 < 2:
                        style = _style(pal["rim"], bold=True)

                # retakan kaca
                cf = _crack_field(x, y, crack)
                if cf > 0.42:
                    char = "*" if cf > 0.8 else ("/" if (col + row) % 2 else "\\")
                    rgb = pal["crack"]
                    style = _style(rgb, bold=True)

                # pecahan menyebar
                sf, sch = _shard_field(x, y, shard_phase)
                if sf > 0.35 and sch:
                    char = sch
                    style = _style(pal["shard"], bold=True)

            else:
                # retakan / pecahan bisa keluar dari siluet mata
                cf = _crack_field(x, y, crack)
                if cf > 0.58:
                    char = "*" if cf > 0.84 else ("/" if (col + row) % 2 else "\\")
                    style = _style(pal["crack"], bold=True)
                sf, sch = _shard_field(x, y, shard_phase)
                if sf > 0.35 and sch:
                    char = sch
                    style = _style(pal["shard"], bold=True)

            if style is None:
                text.append(char)
            else:
                text.append(char, style=style)
        rows.append(text)
    return rows


# ------------------------------ public API ----------------------------------
def eye_lines(mode: str = "open", progress: float | None = None) -> list[Text]:
    """Baris-baris Text untuk banner/header."""
    mode = mode if isinstance(mode, str) else "open"
    key = mode.lower()
    if key in ("closed", "shutdown"):
        return _render("closed", 0.0)
    if key in ("crimson", "glitch"):
        return _render(key, 0.0)
    if key in ("crack", "fracture"):
        return _render("crack", 0.0, progress if progress is not None else 0.55)
    if key == "shatter":
        return _render("shatter", 0.0, progress if progress is not None else 0.6)
    if key in ("scan", "connect", "left", "right"):
        return _render("scan", 0.35)
    if key == "blink":
        return _render("closed", 0.0)
    return _render("open", 0.0)


def eye_text(mode: str = "open", progress: float | None = None) -> Text:
    """Satu blok Text multi-baris."""
    lines = eye_lines(mode, progress)
    out = Text()
    for i, ln in enumerate(lines):
        out.append_text(ln)
        if i != len(lines) - 1:
            out.append("\n")
    return out


def live_text(state: str = "open", elapsed: float = 0.0, progress: float | None = None) -> Text:
    """Frame animasi untuk Rich Live (spinner / dump)."""
    key = (state or "open").lower()
    if key in ("open", "breathe", "idle", "boot"):
        return _animated("open", elapsed, progress)
    if key in ("scan", "connect"):
        return _animated("scan", elapsed, progress)
    if key in ("crack", "fracture"):
        return _animated("crack", elapsed, progress)
    if key == "shatter":
        return _animated("shatter", elapsed, progress)
    if key in ("crimson", "glitch"):
        return _animated(key, elapsed, progress)
    if key in ("closed", "shutdown"):
        return _animated("closed", elapsed, progress)
    return _animated("open", elapsed, progress)


def _animated(state: str, t: float, progress: float | None = None) -> Text:
    lines = _render(state, t, progress)
    out = Text()
    for i, ln in enumerate(lines):
        out.append_text(ln)
        if i != len(lines) - 1:
            out.append("\n")
    return out


def eye_panel(mode: str = "open", caption: str | None = None) -> Text:
    """Blok eye + caption opsional di bawahnya."""
    block = eye_text(mode)
    if caption:
        block.append("\n")
        block.append(caption, style="dim")
    return block


# urutan splash: (state, durasi, progress)
_SPLASH_SEQ = (
    ("closed", 0.16, None),
    ("open", 0.22, None),
    ("scan", 0.34, None),
    ("open", 0.14, None),
    ("crack", 0.16, 0.45),
    ("shatter", 0.28, 0.35),
    ("shatter", 0.22, 0.75),
    ("open", 0.30, None),
)


def splash(console, enabled: bool = True) -> None:
    """Animasi mata buka-kedip-retak-pecah-settle (~1.5 detik)."""
    if not enabled or not console.is_terminal:
        return
    try:
        t0 = time.monotonic()
        frames: list[tuple[str, float | None]] = []
        elapsed = 0.0
        seq = []
        for state, dur, prog in _SPLASH_SEQ:
            seq.append((state, dur, prog, elapsed))
            elapsed += dur
        total = elapsed

        with Live(console=console, transient=True, refresh_per_second=24) as live:
            while True:
                now = time.monotonic() - t0
                if now >= total:
                    break
                cur = seq[-1]
                for item in seq:
                    if now < item[3] + item[1]:
                        cur = item
                        break
                state, dur, prog, start = cur
                # progress fracture/shatter diratakan selama durasi
                p = prog
                if prog is not None:
                    local = min(1.0, max(0.0, (now - start) / max(0.01, dur)))
                    if state == "shatter":
                        p = min(1.0, prog + local * 0.25)
                    else:
                        p = min(1.0, prog + local * 0.35)
                live.update(_animated(state, now, p))
                time.sleep(1.0 / 24.0)
    except Exception:
        # animasi gagal bukan alasan bikin tool berhenti
        pass


def boot_line(mode: str = "open") -> str:
    """Satu baris ringkas buat status/help."""
    return f"<eye:{mode}>"


def mode_for_state(state: str) -> str:
    """Map state EyeBridge ke mode frame ASCII."""
    return {
        "boot": "open",
        "breathe": "open",
        "idle": "open",
        "scan": "scan",
        "connect": "scan",
        "fracture": "crack",
        "shatter": "shatter",
        "crimson": "crimson",
        "glitch": "glitch",
        "closed": "closed",
        "shutdown": "closed",
    }.get(state, "open")
