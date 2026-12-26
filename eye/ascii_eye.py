"""Fallback terminal eye — pixels dari preview resmi Shattered ASCII Eye.

Engine GPUNYA (`eye/shattered_eye_ultra.py`) tetap yang dipakai kalau ada
display + ModernGL. Modul ini buat Termux / SSH / headless: nge-render panel
mata asli dari preview.png repo @larpmde (Deathmetal-1/shattered-ascii-eye,
MIT) sebagai half-block truecolor, lalu dianimasikan:

    open / breathe : saccade + kedip alami
    scan           : panel glowing iris (state login / scan server)
    fracture       : retakan merambat sesuai progress dump
    shatter        : panel pecahan kaca penuh
    crimson/glitch : tint merah + baris glitch
    closed         : kelopak nutup

API sama kayak versi lama: eye_lines, eye_text, live_text, eye_panel, splash.
"""
from __future__ import annotations

import math
import time

from rich.live import Live
from rich.text import Text

try:  # dibaca sebagai paket `eye.ascii_eye` atau script lepas
    from . import eye_data
except ImportError:  # pragma: no cover
    import eye_data  # type: ignore

GW = eye_data.GRID_W
GH = eye_data.GRID_H
_N = GW * GH * 3
_ROWS = GH // 2

_OPEN = eye_data.get_panel("OPEN")
_SHATTER = eye_data.get_panel("SHATTER")
_SCAN = eye_data.get_panel("SCAN")
_BLACK = bytes(_N)


def _hash01(x: int, y: int) -> float:
    h = (x * 374761393 + y * 668265263) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF) / 65535.0


def _squash(src: bytes, openness: float, dim: float = 1.0) -> bytearray:
    """Tutup/buka kelopak dengan memampatkan gambar secara vertikal."""
    if openness >= 0.999 and dim >= 0.999:
        return bytearray(src)
    out = bytearray(_N)
    cy = (GH - 1) / 2.0
    op = max(0.03, min(1.0, openness))
    for y in range(GH):
        sy = cy + (y - cy) / op
        sy0 = int(sy)
        if sy0 < 0 or sy0 >= GH:
            continue
        # interpolasi linear antar baris sumber
        sy1 = min(GH - 1, sy0 + 1)
        f = sy - sy0
        base_dst = y * GW * 3
        base_a = sy0 * GW * 3
        base_b = sy1 * GW * 3
        for i in range(GW * 3):
            v = src[base_a + i] * (1.0 - f) + src[base_b + i] * f
            v *= dim
            out[base_dst + i] = 255 if v > 255 else int(v)
    return out


def _shift_x(src: bytes, dx: int) -> bytearray:
    if dx == 0:
        return bytearray(src)
    out = bytearray(_N)
    for y in range(GH):
        row = y * GW * 3
        for x in range(GW):
            sx = x - dx
            if 0 <= sx < GW:
                di = row + x * 3
                si = row + sx * 3
                out[di:di + 3] = src[si:si + 3]
    return out


def _tint(src: bytes | bytearray, r_mul: float, g_mul: float, b_mul: float,
          add_r: int = 0) -> bytearray:
    out = bytearray(len(src))
    for i in range(0, len(src), 3):
        r = src[i] * r_mul + add_r
        g = src[i + 1] * g_mul
        b = src[i + 2] * b_mul
        out[i] = 255 if r > 255 else int(r)
        out[i + 1] = 255 if g > 255 else int(g)
        out[i + 2] = 255 if b > 255 else int(b)
    return out


def _crack_mix(base: bytes | bytearray, shat: bytes, p: float) -> bytearray:
    """Tampilkan SHATTER di area retakan yang merambat dari tengah."""
    if p <= 0.01:
        return bytearray(base)
    if p >= 0.999:
        return bytearray(shat)
    out = bytearray(len(base))
    cx = (GW - 1) / 2.0
    cy = (GH - 1) / 2.0
    reach = p * 1.55
    for y in range(GH):
        dy = (y - cy) / (GH / 2.0)
        for x in range(GW):
            dx = (x - cx) / (GW / 2.0)
            r = math.hypot(dx, dy)
            n = _hash01(x, y)
            if r * 0.82 + n * 0.38 < reach:
                i = (y * GW + x) * 3
                out[i:i + 3] = shat[i:i + 3]
            else:
                i = (y * GW + x) * 3
                out[i:i + 3] = base[i:i + 3]
    return out


def _glitch_rows(buf: bytearray, tick: int) -> bytearray:
    out = bytearray(buf)
    for y in range(GH):
        h = _hash01(y, tick)
        if h > 0.72:
            sh = int(h * 7) - 3
            if sh:
                row = bytearray(out[y * GW * 3:(y + 1) * GW * 3])
                for x in range(GW):
                    sx = (x - sh) % GW
                    di = y * GW * 3 + x * 3
                    si = sx * 3
                    out[di:di + 3] = row[si:si + 3]
            if h > 0.88:  # garis merah horizontal
                for x in range(GW):
                    i = (y * GW + x) * 3
                    out[i] = min(255, out[i] + 110)
                    out[i + 1] //= 3
                    out[i + 2] //= 3
    return out


def _pose(state: str, t: float, progress: float | None) -> bytearray:
    state = (state or "open").lower()

    if state in ("open", "breathe", "idle", "boot", "connect_ok"):
        dx = int(round(1.1 * math.sin(t * 0.85) + 0.5 * math.sin(t * 2.1 + 1.1)))
        blink_phase = t % 3.4
        openness = 1.0
        if blink_phase > 3.16:
            k = (blink_phase - 3.16) / 0.24
            openness = 0.05 + 0.95 * abs(k - 0.5) * 2.0
        return _squash(_shift_x(_OPEN, dx), openness)
    if state in ("scan", "connect"):
        dx = int(round(1.4 * math.sin(t * 4.0)))
        return _shift_x(_SCAN, dx)
    if state in ("crack", "fracture"):
        p = 0.55 if progress is None else max(0.0, min(1.0, float(progress)))
        return _crack_mix(_OPEN, _SHATTER, 0.10 + 0.90 * p)
    if state == "shatter":
        p = 0.7 if progress is None else max(0.0, min(1.0, float(progress)))
        base = _crack_mix(_OPEN, _SHATTER, 0.5 + 0.5 * p)
        # getar halus di awal pecahan
        dx = int(round(math.sin(t * 46.0) * (1.0 - min(1.0, t / 0.45))))
        return _shift_x(base, dx)
    if state == "crimson":
        dx = int(round(0.8 * math.sin(t * 11.0)))
        red = _tint(_shift_x(_OPEN, dx), 1.35, 0.32, 0.36, add_r=14)
        return red
    if state == "glitch":
        red = _tint(_SHATTER if int(t * 7) % 3 == 0 else _OPEN, 1.4, 0.28, 0.32, add_r=18)
        return _glitch_rows(red, int(t * 14))
    if state in ("closed", "shutdown"):
        return _squash(_OPEN, 0.04, 0.55)
    return _shift_x(_OPEN, 0)


def _buf_to_lines(buf: bytes) -> list[Text]:
    rows: list[Text] = []
    for r in range(_ROWS):
        ytop = r * 2
        ybot = ytop + 1
        text = Text()
        base_t = ytop * GW * 3
        base_b = ybot * GW * 3
        for x in range(GW):
            it = base_t + x * 3
            ib = base_b + x * 3
            tr, tg, tb = buf[it], buf[it + 1], buf[it + 2]
            br, bg, bb = buf[ib], buf[ib + 1], buf[ib + 2]
            t_dark = tr + tg + tb < 30
            b_dark = br + bg + bb < 30
            if t_dark and b_dark:
                text.append(" ")
            elif not t_dark and b_dark:
                text.append("▀", style=f"rgb({tr},{tg},{tb})")
            elif t_dark and not b_dark:
                text.append("▄", style=f"rgb({br},{bg},{bb})")
            else:
                text.append("▀", style=f"rgb({tr},{tg},{tb}) on rgb({br},{bg},{bb})")
        rows.append(text)
    return rows


def _lines_for(state: str, t: float = 0.0, progress: float | None = None) -> list[Text]:
    return _buf_to_lines(_pose(state, t, progress))


# ------------------------------ public API ----------------------------------
def eye_lines(mode: str = "open", progress: float | None = None) -> list[Text]:
    """14 baris Text (eye asli dari preview repo) buat banner/header."""
    return _lines_for(mode or "open", 0.0, progress)


def eye_text(mode: str = "open", progress: float | None = None) -> Text:
    lines = eye_lines(mode, progress)
    out = Text()
    for i, ln in enumerate(lines):
        out.append_text(ln)
        if i != len(lines) - 1:
            out.append("\n")
    return out


def _animated(state: str, t: float, progress: float | None = None) -> Text:
    lines = _lines_for(state, t, progress)
    out = Text()
    for i, ln in enumerate(lines):
        out.append_text(ln)
        if i != len(lines) - 1:
            out.append("\n")
    return out


def live_text(state: str = "open", elapsed: float = 0.0, progress: float | None = None) -> Text:
    """Frame animasi buat Rich Live (spinner scan / dump)."""
    key = (state or "open").lower()
    if key in ("crack", "fracture"):
        return _animated("fracture", elapsed, progress)
    if key in ("scan", "connect"):
        return _animated("scan", elapsed, progress)
    if key == "shatter":
        return _animated("shatter", elapsed, progress)
    if key in ("crimson", "glitch"):
        return _animated(key, elapsed, progress)
    if key in ("closed", "shutdown"):
        return _animated("closed", elapsed, progress)
    return _animated("open", elapsed, progress)


def eye_panel(mode: str = "open", caption: str | None = None) -> Text:
    block = eye_text(mode)
    if caption:
        block.append("\n")
        block.append(caption, style="dim")
    return block


# (state, durasi, progress awal, progress akhir)
_SPLASH_SEQ = (
    ("closed", 0.16, None, None),
    ("open", 0.34, None, None),
    ("scan", 0.38, None, None),
    ("open", 0.12, None, None),
    ("fracture", 0.26, 0.15, 0.92),
    ("shatter", 0.42, 0.4, 1.0),
    ("open", 0.28, None, None),
)


def splash(console, enabled: bool = True) -> None:
    """Animasi boot: buka, scan, retak, pecah, balik tenang (~1.9 detik)."""
    if not enabled or not console.is_terminal:
        return
    try:
        t0 = time.monotonic()
        schedule = []
        elapsed = 0.0
        for state, dur, p0, p1 in _SPLASH_SEQ:
            schedule.append((state, dur, p0, p1, elapsed))
            elapsed += dur
        total = elapsed
        with Live(console=console, transient=True, refresh_per_second=22) as live:
            while True:
                now = time.monotonic() - t0
                if now >= total:
                    break
                cur = schedule[-1]
                for item in schedule:
                    if now < item[4] + item[1]:
                        cur = item
                        break
                state, dur, p0, p1, start = cur
                local = min(1.0, max(0.0, (now - start) / max(0.01, dur)))
                prog = None if p0 is None else p0 + (p1 - p0) * local
                live.update(_animated(state, now, prog))
                time.sleep(1.0 / 22.0)
    except Exception:
        # animasi gagal bukan alasan bikin tool berhenti
        pass


def boot_line(mode: str = "open") -> str:
    return f"<eye:{mode}>"


def mode_for_state(state: str) -> str:
    """Map state EyeBridge ke mode panel."""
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
