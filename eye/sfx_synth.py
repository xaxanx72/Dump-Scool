"""
sfx_synth.py — Procedural Studio Glass-Crack, Shatter & Portal Foley Synthesizer
Works 100% standalone (synthesizes pure stereo foley WAV) OR mixes cleanly over any user-supplied
music track (`--audio track.mp3/.wav`) with a seamless 0.42s cosine loop crossfade and linear headroom.

Author: @larpmde (https://t.me/larpmde)
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, filtfilt

from eye_core import DURATION, T_CRACK_1, T_CRACK_3, T_DROP, T_SILENCE

SR = 48000


def _bandpass(x: np.ndarray, lo: float, hi: float, sr: int = SR, order: int = 3) -> np.ndarray:
    nyq = 0.5 * sr
    b, a = butter(order, [max(20.0, lo) / nyq, min(nyq * 0.96, hi) / nyq], btype="band")
    return filtfilt(b, a, x).astype(np.float32)


def _highpass(x: np.ndarray, cutoff: float, sr: int = SR, order: int = 3) -> np.ndarray:
    nyq = 0.5 * sr
    b, a = butter(order, min(nyq * 0.95, cutoff) / nyq, btype="high")
    return filtfilt(b, a, x).astype(np.float32)


def _synth_glass_crack(
    rng: np.random.Generator,
    dur: float = 0.22,
    brightness: float = 1.0,
    density: int = 5,
    pan: float = 0.0,
) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    mono = np.zeros(n, dtype=np.float32)

    for k in range(density):
        delay_s = 0.0 if k == 0 else float(rng.uniform(0.002, 0.036))
        i0 = int(delay_s * SR)
        if i0 >= n - 64:
            continue
        seg_n = min(n - i0, int(0.028 * SR))
        ts = np.arange(seg_n, dtype=np.float32) / SR
        env = np.exp(-ts * rng.uniform(160.0, 340.0))
        burst = rng.normal(0.0, 1.0, size=seg_n).astype(np.float32) * env
        burst = _bandpass(burst, 1600.0 * brightness, 13500.0, order=2)
        amp = 1.0 if k == 0 else rng.uniform(0.28, 0.68)
        mono[i0 : i0 + seg_n] += burst * amp

    modal_freqs = rng.uniform(2400.0, 10800.0, size=9) * brightness
    for f in modal_freqs:
        if f >= 18500.0:
            continue
        decay = rng.uniform(28.0, 95.0)
        ph = rng.uniform(0.0, 2.0 * np.pi)
        f_inst = f * (1.0 + 0.018 * np.exp(-t * 140.0))
        phase = 2.0 * np.pi * np.cumsum(f_inst) / SR + ph
        mono += np.sin(phase).astype(np.float32) * np.exp(-t * decay) * rng.uniform(0.04, 0.11)

    body = rng.normal(0.0, 1.0, size=n).astype(np.float32) * np.exp(-t * 190.0)
    body = _bandpass(body, 650.0, 2600.0, order=2)
    mono += body * 0.42

    mono /= float(np.max(np.abs(mono)) + 1e-6)
    shift = int(0.00045 * SR)
    l_sig = mono.copy()
    r_sig = np.roll(mono, shift if pan >= 0 else -shift)
    l_gain = np.sqrt(0.5 * (1.0 - np.clip(pan, -0.85, 0.85)))
    r_gain = np.sqrt(0.5 * (1.0 + np.clip(pan, -0.85, 0.85)))
    return np.stack([l_sig * l_gain, r_sig * r_gain], axis=-1).astype(np.float32)


def _synth_glass_shatter_explosion(rng: np.random.Generator, dur: float = 1.95) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    st = np.zeros((n, 2), dtype=np.float32)

    for ch in range(2):
        noise = rng.normal(0.0, 1.0, size=n).astype(np.float32)
        env = np.exp(-t * 22.0) * 0.72 + np.exp(-t * 85.0) * 0.85
        st[:, ch] += _highpass(noise * env, 560.0, order=3) * 0.55

    for k in range(48):
        t_start = float(rng.exponential(0.24)) if k < 34 else float(rng.uniform(0.28, 1.48))
        i0 = int(t_start * SR)
        if i0 >= n - 256:
            continue
        seg_n = min(n - i0, int(float(rng.uniform(0.07, 0.34)) * SR))
        ts = np.arange(seg_n, dtype=np.float32) / SR
        f0 = float(rng.uniform(2200.0, 12800.0))
        f1 = f0 * float(rng.uniform(1.42, 2.38))
        dec = float(rng.uniform(14.0, 48.0))
        ping = (
            np.sin(2.0 * np.pi * f0 * ts) * np.exp(-ts * dec)
            + 0.45 * np.sin(2.0 * np.pi * min(19000.0, f1) * ts + 1.1) * np.exp(-ts * dec * 1.6)
        ).astype(np.float32)
        click = rng.normal(0.0, 1.0, size=seg_n).astype(np.float32) * np.exp(-ts * 420.0)
        ping = ping * 0.65 + click * 0.35

        pan = float(rng.uniform(-0.92, 0.92))
        amp = float(rng.uniform(0.06, 0.24)) * np.exp(-t_start * 1.15)
        st[i0 : i0 + seg_n, 0] += ping * amp * np.sqrt(0.5 * (1.0 - pan))
        st[i0 : i0 + seg_n, 1] += ping * amp * np.sqrt(0.5 * (1.0 + pan))

    return (st / float(np.max(np.abs(st)) + 1e-6)).astype(np.float32)


def _synth_portal_whoosh(rng: np.random.Generator, dur: float = 1.45, peak_u: float = 0.48, reverse: bool = False) -> np.ndarray:
    n = int(dur * SR)
    u = np.arange(n, dtype=np.float32) / float(n)
    if reverse:
        u = 1.0 - u

    u_a = np.clip(u / max(peak_u, 1e-4), 0.0, 1.0)
    u_b = np.clip((u - peak_u) / max(1.0 - peak_u, 1e-4), 0.0, 1.0)
    env = np.where(
        u < peak_u,
        np.clip(np.sin(u_a * 0.5 * np.pi), 0.0, 1.0) ** 1.6,
        np.clip(np.cos(u_b * 0.5 * np.pi), 0.0, 1.0) ** 1.4,
    ).astype(np.float32)

    st = np.zeros((n, 2), dtype=np.float32)
    for ch in range(2):
        noise = rng.normal(0.0, 1.0, size=n).astype(np.float32)
        b_lo = _bandpass(noise, 180.0, 620.0, order=2)
        b_md = _bandpass(noise, 550.0, 1850.0, order=2)
        b_hi = _bandpass(noise, 1600.0, 5200.0, order=2)

        w_hi = np.exp(-((u - peak_u) / 0.18) ** 2).astype(np.float32)
        w_md = np.exp(-((u - peak_u) / 0.34) ** 2).astype(np.float32)
        w_lo = (1.0 - 0.5 * w_hi).astype(np.float32)
        rush = (b_lo * w_lo * 0.52 + b_md * w_md * 0.72 + b_hi * w_hi * 0.45) * env

        f_glide = 520.0 + 780.0 * w_hi + (35.0 if ch == 1 else -35.0)
        ph = 2.0 * np.pi * np.cumsum(f_glide) / SR
        st[:, ch] = rush + np.sin(ph).astype(np.float32) * (w_hi ** 1.6) * env * 0.08

    return (st / float(np.max(np.abs(st)) + 1e-6)).astype(np.float32)


def _synth_spatial_breeze(rng: np.random.Generator, dur: float = 0.85, pan: float = -0.75) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    env = (np.sin((t / dur) * np.pi) ** 1.8).astype(np.float32)
    noise = rng.normal(0.0, 1.0, size=n).astype(np.float32)
    airy = _bandpass(noise, 1200.0, 4600.0, order=2) * env
    tone = (np.sin(2.0 * np.pi * 2180.0 * t) * 0.5 + np.sin(2.0 * np.pi * 3270.0 * t) * 0.3) * (env ** 2) * 0.12
    mono = airy + tone.astype(np.float32)
    mono /= float(np.max(np.abs(mono)) + 1e-6)
    l_g = np.sqrt(0.5 * (1.0 - np.clip(pan, -0.9, 0.9)))
    r_g = np.sqrt(0.5 * (1.0 + np.clip(pan, -0.9, 0.9)))
    return np.stack([mono * l_g, mono * r_g], axis=-1).astype(np.float32)


def _add_dark_reverb(sig: np.ndarray, decay: float = 0.46, mix: float = 0.32) -> np.ndarray:
    n = sig.shape[0]
    wet = np.zeros_like(sig)
    taps = [
        (0.031, 0.48, 0.0, 1.0),
        (0.053, 0.40, 1.0, 0.0),
        (0.089, 0.34, 0.3, 0.7),
        (0.137, 0.26, 0.7, 0.3),
        (0.211, 0.20, 0.1, 0.9),
        (0.317, 0.14, 0.9, 0.1),
    ]
    for d_s, g, gl, gr in taps:
        d = int(d_s * SR)
        if d < n:
            wet[d:, 0] += sig[:-d, 0] * g * decay * (0.5 + 0.5 * gl) + sig[:-d, 1] * g * decay * 0.3
            wet[d:, 1] += sig[:-d, 1] * g * decay * (0.5 + 0.5 * gr) + sig[:-d, 0] * g * decay * 0.3
    wet[:, 0] = _bandpass(wet[:, 0], 400.0, 6800.0, order=2)
    wet[:, 1] = _bandpass(wet[:, 1], 400.0, 6800.0, order=2)
    return (sig * (1.0 - mix) + wet * mix).astype(np.float32)


def build_sfx_track(
    out_wav: str,
    music_path: str | None = None,
    audio_start: float = 0.0,
) -> str:
    """
    Build a clean 22.00s 48kHz stereo WAV containing procedural glass-crack/shatter/portal foley.
    If `music_path` (MP3/WAV/FLAC) is supplied, slices `[audio_start, audio_start + 22s]` via FFmpeg,
    applies a seamless 0.42s cosine loop crossfade, and layers the foley with clean -2.0 dBFS headroom.
    """
    n_tot = int(round(DURATION * SR))
    music = np.zeros((n_tot, 2), dtype=np.float32)

    if music_path and os.path.exists(music_path):
        xfade_s = 0.42
        ss_start = max(0.0, audio_start - xfade_s)
        pad_pre = audio_start - ss_start
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            tmp_wav = tf.name
        try:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-ss", f"{ss_start:.3f}",
                    "-t", f"{DURATION + pad_pre:.3f}",
                    "-i", music_path,
                    "-ar", str(SR), "-ac", "2", tmp_wav,
                ],
                check=True,
            )
            sr, raw_i16 = wavfile.read(tmp_wav)
            raw = raw_i16.astype(np.float32) / 32768.0
            if raw.ndim == 1:
                raw = np.stack([raw, raw], axis=-1)
            n_pre = int(round(pad_pre * sr))
            seg = raw[n_pre : n_pre + n_tot].copy()
            if seg.shape[0] < n_tot:
                seg = np.pad(seg, ((0, n_tot - seg.shape[0]), (0, 0)))
            n_xf = min(n_pre, int(round(xfade_s * sr)))
            if n_xf > 64:
                pre_roll = raw[n_pre - n_xf : n_pre]
                u = np.linspace(0.0, 1.0, n_xf, dtype=np.float32)[:, None]
                seg[-n_xf:] = seg[-n_xf:] * np.cos(u * 0.5 * np.pi) + pre_roll * np.sin(u * 0.5 * np.pi)
            music = seg
        finally:
            if os.path.exists(tmp_wav):
                os.remove(tmp_wav)

    sfx_bus = np.zeros((n_tot, 2), dtype=np.float32)
    rng = np.random.default_rng(2026)

    def place(clip: np.ndarray, t_sec: float, gain: float):
        i0 = int(round(t_sec * SR))
        i1 = min(n_tot, i0 + clip.shape[0])
        if i0 < n_tot and i1 > i0:
            sfx_bus[i0:i1] += clip[: i1 - i0] * gain

    place(_synth_portal_whoosh(rng, dur=0.95, peak_u=0.60, reverse=True), 5.95, 0.07)
    place(_synth_glass_crack(rng, dur=0.18, brightness=1.08, density=4, pan=-0.28), T_CRACK_1, 0.44)
    place(_synth_glass_crack(rng, dur=0.26, brightness=1.16, density=7, pan=0.22), T_SILENCE, 0.56)
    place(_synth_glass_crack(rng, dur=0.16, brightness=1.28, density=4, pan=-0.38), T_SILENCE + 0.052, 0.34)
    place(_synth_glass_crack(rng, dur=0.20, brightness=1.24, density=6, pan=0.10), T_CRACK_3, 0.52)
    place(_synth_glass_crack(rng, dur=0.11, brightness=1.42, density=3, pan=-0.15), T_CRACK_3 + 0.078, 0.30)
    place(_synth_glass_shatter_explosion(rng, dur=1.95), T_DROP, 0.62)
    place(_synth_portal_whoosh(rng, dur=1.45, peak_u=0.45, reverse=False), 10.02, 0.15)
    place(_synth_spatial_breeze(rng, dur=0.90, pan=-0.78), 12.85, 0.055)
    place(_synth_spatial_breeze(rng, dur=0.90, pan= 0.78), 15.25, 0.055)
    place(_synth_spatial_breeze(rng, dur=0.90, pan=-0.74), 17.40, 0.055)
    place(_synth_portal_whoosh(rng, dur=1.55, peak_u=0.68, reverse=True), 19.35, 0.12)

    sfx_bus = _add_dark_reverb(sfx_bus, decay=0.46, mix=0.32)

    if music_path and os.path.exists(music_path):
        mixed = music * 0.78 + sfx_bus * 0.65
    else:
        # Standalone foley-only track with subtle dark atmospheric drone during the 3D world flight
        t_all = np.arange(n_tot, dtype=np.float32) / SR
        drone_env = np.clip((t_all - T_DROP) / 0.6, 0.0, 1.0) * np.clip((20.9 - t_all) / 1.2, 0.0, 1.0)
        drone_l = (np.sin(2.0 * np.pi * 55.0 * t_all) * 0.45 + np.sin(2.0 * np.pi * 82.4 * t_all) * 0.25) * drone_env * 0.22
        drone_r = (np.sin(2.0 * np.pi * 55.3 * t_all) * 0.45 + np.sin(2.0 * np.pi * 82.1 * t_all) * 0.25) * drone_env * 0.22
        mixed = np.stack([drone_l, drone_r], axis=-1).astype(np.float32) + sfx_bus * 0.85

    nyq = 0.5 * SR
    b_hp, a_hp = butter(2, 28.0 / nyq, btype="high")
    mixed[:, 0] = filtfilt(b_hp, a_hp, mixed[:, 0]).astype(np.float32)
    mixed[:, 1] = filtfilt(b_hp, a_hp, mixed[:, 1]).astype(np.float32)

    peak_lin = float(np.max(np.abs(mixed)) + 1e-9)
    target_lin = 10.0 ** (-2.0 / 20.0)
    if peak_lin > target_lin:
        mixed = mixed * (target_lin / peak_lin)

    wavfile.write(out_wav, SR, (mixed * 32767.0).astype(np.int16))
    return out_wav
