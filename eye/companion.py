#!/usr/bin/env python3
"""Sekolah Dumper — GPU eye companion window.

Proses terpisah yang jalan di samping `sekolah_dump.py`. Membaca state dari
`~/.sekolah_dump/eye_state.json` (ditulis oleh EyeBridge di sekolah_dump.py)
lalu memutar timeline engine "Shattered ASCII Eye" (@larpmde, MIT) sesuai mode:

    breathe / scan   → mata terbuka, saccade + kedip alami
    fracture         → retakan kaca mengikuti progress dump (0..1)
    shatter          → ledakan shard + terbang ke canyon, lalu balik tenang
    crimson / glitch → mata + tint merah (error / token habis)
    closed           → kelopak nutup (maintenance)
    shutdown         → mata menutup lalu diam

Kalau GPU / OpenGL / dependensi tidak ada, keluar dengan kode 3 tanpa suara —
sekolah_dump.py otomatis pakai fallback ASCII (`eye/ascii_eye.py`).

Jalankan manual untuk tes:
    python eye/companion.py --size mini
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

STATE_DEFAULT = Path.home() / ".sekolah_dump" / "eye_state.json"

# Ranges timeline engine (detik)
T_BREATHE_LO = 0.05
T_BREATHE_HI = 5.95
T_CLOSED_HOLD = 7.35
T_SHUTDOWN_START = 5.95
T_SHUTDOWN_END = 6.90
T_SHATTER_END = 2.60  # detik setelah T_DROP sebelum balik ke breathe
T_GLITCH_HOLD = 1.1


# ------------------------------ helpers -------------------------------------
def _now() -> float:
    return time.monotonic()


def _pid_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return True
    try:
        if sys.platform == "win32":
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not h:
                return False
            code = ctypes.c_ulong(0)
            ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
            k32.CloseHandle(h)
            return bool(ok) and code.value == 259  # STILL_ACTIVE
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, AttributeError):
        return False


def _read_state(path: Path, last_mtime: float) -> tuple[dict | None, float]:
    try:
        st = path.stat()
    except OSError:
        return None, last_mtime
    if st.st_mtime == last_mtime:
        return None, last_mtime
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, st.st_mtime
    if not isinstance(data, dict):
        return None, st.st_mtime
    return data, st.st_mtime


def _log(msg: str) -> None:
    try:
        base = Path.home() / ".sekolah_dump" / "logs"
        base.mkdir(parents=True, exist_ok=True)
        with open(base / "eye.log", "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")
    except OSError:
        pass


# ------------------------------ timeline ------------------------------------
class EyeClock:
    """Menerjemahkan mode dari state file menjadi posisi waktu timeline engine."""

    def __init__(self) -> None:
        self.mode = "breathe"
        self.t = 0.35
        self.fracture_target = 8.48
        self.auto_return_at = 0.0  # monotonic; 0 = tidak ada auto-return
        self.last_seq = None

    def _enter(self, mode: str) -> None:
        self.auto_return_at = 0.0
        if mode in ("breathe", "scan", "crimson"):
            if not (T_BREATHE_LO <= self.t <= T_BREATHE_HI):
                self.t = 0.30
        elif mode == "fracture":
            self.t = 8.44
        elif mode == "shatter":
            self.t = 9.00  # tepat sebelum T_DROP
        elif mode == "glitch":
            self.t = 0.30
            self.auto_return_at = _now() + T_GLITCH_HOLD
        elif mode == "closed":
            self.t = T_CLOSED_HOLD
        elif mode == "shutdown":
            self.t = T_SHUTDOWN_START

    def update(self, state: dict, T_DROP: float, T_CRACK_1: float, dt: float) -> None:
        # auto-return dari glitch dicek tiap frame (bukan cuma saat event baru)
        if self.auto_return_at and _now() >= self.auto_return_at:
            self.auto_return_at = 0.0
            self.mode = "breathe"
            self.t = 0.30
            return
        # state file dibaca ulang terus-menerus; hanya bereaksi ke seq baru
        seq = state.get("seq")
        if seq == self.last_seq:
            return
        self.last_seq = seq
        mode = str(state.get("mode") or "breathe").lower()
        progress = state.get("progress")
        # jangan potong animasi shatter sebelum selesai walau parent kirim "breathe"
        if (self.mode == "shatter" and self.t < T_DROP + T_SHATTER_END
                and mode in ("breathe", "scan", "idle")):
            return
        if mode != self.mode:
            self.mode = mode
            self._enter(mode)
            _log(f"mode -> {mode} (t={self.t:.2f})")
        if mode == "fracture":
            try:
                p = max(0.0, min(1.0, float(progress)))
            except (TypeError, ValueError):
                p = 0.0
            lo, hi = T_CRACK_1 - 0.10, T_DROP - 0.03
            self.fracture_target = lo + p * (hi - lo)

    def tick(self, dt: float, T_DROP: float) -> None:
        span = T_BREATHE_HI - T_BREATHE_LO
        if self.mode in ("breathe", "scan", "crimson"):
            speed = 1.45 if self.mode == "scan" else 1.0
            self.t = T_BREATHE_LO + ((self.t - T_BREATHE_LO + dt * speed) % span)
        elif self.mode == "fracture":
            self.t += (self.fracture_target - self.t) * min(1.0, dt * 9.0)
        elif self.mode == "shatter":
            self.t += dt
            if self.t > T_DROP + T_SHATTER_END:
                self.mode = "breathe"
                self.t = 0.30
        elif self.mode == "glitch":
            self.t = T_BREATHE_LO + ((self.t - T_BREATHE_LO + dt * 1.6) % span)
        elif self.mode == "closed":
            self.t = T_CLOSED_HOLD
        elif self.mode == "shutdown":
            self.t = min(T_SHUTDOWN_END, self.t + dt * 1.15)

    @property
    def tint(self) -> tuple[int, float]:
        """(r, alpha) overlay merah untuk state error."""
        if self.mode in ("crimson", "glitch"):
            return 255, 0.22 if self.mode == "crimson" else 0.14
        return 0, 0.0


# ------------------------------ window --------------------------------------
def _pin_topmost(win_w: int, win_h: int) -> None:
    """Pojok kanan atas + always-on-top (best-effort per OS)."""
    if sys.platform == "win32":
        try:
            import pygame
            hwnd = pygame.display.get_wm_info().get("window")
            if hwnd:
                # HWND_TOPMOST + SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
                ctypes.windll.user32.SetWindowPos(
                    ctypes.c_void_p(hwnd), ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010
                )
        except Exception:
            pass


def main() -> int:
    ap = argparse.ArgumentParser(description="Sekolah Dumper — GPU eye companion")
    ap.add_argument("--state", default=str(STATE_DEFAULT))
    ap.add_argument("--parent-pid", type=int, default=0)
    ap.add_argument("--size", choices=("mini", "full"), default="mini")
    ap.add_argument("--height", type=int, default=0, help="tinggi window (default: mini 480 / full 960)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--lite", type=float, default=0.0, help="0 = auto (mini pakai lite)")
    args = ap.parse_args()

    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    os.environ.setdefault("SEKOLAH_EYE_CACHE", str(Path.home() / ".sekolah_dump" / "world_cache.npz"))
    if args.lite > 0:
        os.environ["SEKOLAH_EYE_LITE"] = str(max(0.08, min(1.0, args.lite)))
    elif "SEKOLAH_EYE_LITE" not in os.environ:
        os.environ["SEKOLAH_EYE_LITE"] = "0.45" if args.size == "mini" else "1.0"

    try:
        import numpy as np  # noqa: F401
        import pygame
        from scipy.ndimage import gaussian_filter1d

        import shattered_eye_ultra as eng
    except Exception as exc:  # noqa: BLE001
        _log(f"companion tidak bisa mulai (dependensi): {exc!r}")
        return 3

    state_path = Path(args.state).expanduser()
    target_h = args.height or (480 if args.size == "mini" else 960)
    target_h = max(360, min(1920, target_h))
    target_w = int(round(target_h * 9 / 16))

    renderer = None
    try:
        audio = eng.build_synthetic_audio_envelopes()
        sub_sustain = gaussian_filter1d(audio["sub"], sigma=10.0).astype(np.float32)
        cam_z_prof, vel_prof, t_cross = eng.build_master_cam_z_profile(audio)

        renderer = eng.TikTokUltraRenderer(target_w, target_h, ss=1)
        # priming frozen shatter texture
        _ = renderer.render_frame_at_time(
            eng.T_DROP - 0.02, audio, sub_sustain, cam_z_prof, vel_prof, t_cross
        )
    except Exception as exc:  # noqa: BLE001
        _log(f"companion gagal init renderer: {exc!r}")
        try:
            if renderer is not None:
                renderer.release()
        except Exception:
            pass
        return 3

    try:
        pygame.init()
        info = pygame.display.Info()
        max_h = max(360, int(info.current_h * 0.86))
        disp_h = target_h
        if disp_h > max_h:
            disp_h = max_h
        disp_w = int(round(disp_h * 9 / 16))

        x = max(0, info.current_w - disp_w - 16)
        y = 16
        if args.size == "full":
            x = max(0, (info.current_w - disp_w) // 2)
            y = max(0, (info.current_h - disp_h) // 2)
        os.environ["SDL_VIDEO_WINDOW_POS"] = f"{x},{y}"

        screen = pygame.display.set_mode((disp_w, disp_h), pygame.RESIZABLE)
        pygame.display.set_caption("Sekolah Dumper — ASCII Eye")
        fullscreen = False
        if args.size == "mini":
            _pin_topmost(disp_w, disp_h)
    except Exception as exc:  # noqa: BLE001
        _log(f"companion gagal buka window: {exc!r}")
        try:
            renderer.release()
        except Exception:
            pass
        return 3

    clock = pygame.time.Clock()
    eye_clock = EyeClock()
    state: dict = {"mode": "breathe", "seq": 0}
    last_mtime = -1.0
    last_parent_check = 0.0
    last_caption = ""
    running = True

    try:
        while running:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN:
                    if ev.key in (pygame.K_ESCAPE, pygame.K_q):
                        running = False
                    elif ev.key == pygame.K_f and args.size == "full":
                        fullscreen = not fullscreen
                        if fullscreen:
                            screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                        else:
                            screen = pygame.display.set_mode((disp_w, disp_h), pygame.RESIZABLE)

            # baca state file (hanya kalau mtime berubah)
            new_state, last_mtime = _read_state(state_path, last_mtime)
            if new_state is not None:
                state = new_state
                if str(state.get("event") or "").lower() == "exit":
                    break

            now = _now()
            if args.parent_pid and now - last_parent_check > 1.0:
                last_parent_check = now
                if not _pid_alive(args.parent_pid):
                    break

            dt = min(0.1, clock.tick(args.fps) / 1000.0)
            if dt <= 0:
                dt = 1.0 / max(1, args.fps)
            eye_clock.update(state, eng.T_DROP, eng.T_CRACK_1, dt)
            eye_clock.tick(dt, eng.T_DROP)

            try:
                pil_im = renderer.render_frame_at_time(
                    eye_clock.t, audio, sub_sustain, cam_z_prof, vel_prof, t_cross
                )
            except Exception as exc:  # noqa: BLE001
                _log(f"render error t={eye_clock.t:.2f}: {exc!r}")
                time.sleep(0.25)
                continue

            surf = pygame.image.frombuffer(pil_im.tobytes(), (target_w, target_h), "RGB")

            tint_r, tint_a = eye_clock.tint
            if tint_a > 0 and tint_r:
                ov = pygame.Surface((target_w, target_h))
                ov.fill((tint_r, 0, 0))
                ov.set_alpha(int(255 * tint_a))
                surf.blit(ov, (0, 0))

            sw, sh = screen.get_size()
            screen.fill((0, 0, 0))
            scale = min(sw / float(target_w), sh / float(target_h))
            tw, th = max(1, int(target_w * scale)), max(1, int(target_h * scale))
            if (tw, th) != (target_w, target_h):
                surf = pygame.transform.smoothscale(surf, (tw, th))
            screen.blit(surf, ((sw - tw) // 2, (sh - th) // 2))
            pygame.display.flip()

            cap = f"Sekolah Dumper — ASCII Eye · {eye_clock.mode}"
            if cap != last_caption:
                last_caption = cap
                pygame.display.set_caption(cap)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            pygame.quit()
        except Exception:
            pass
        try:
            if renderer is not None:
                renderer.release()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
