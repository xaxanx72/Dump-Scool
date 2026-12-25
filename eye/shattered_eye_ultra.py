"""
shattered_eye_ultra.py — Shattered ASCII Eye -> Gothic Point-Cloud Canyon (Infinite Loop)
100% Procedural GPU Renderer (Python + ModernGL / GLSL, 2x SSAA 2160x3840 -> 1080x1920 + CAS Sharpening)

Features:
  - 3D spherical tilted panic ASCII Eye (`135x160` Consolas Bold) with live facial wrinkles & CV tracking HUD
  - 3-stage procedural glass fracture -> 56 3D Fresnel obsidian glass shards + crimson code tear
  - Seamless 3D fly-through into a 620,000-point Gothic crystalline cathedral canyon + monolith focal landmark
  - 3D falling Consolas code rain + 3 world-anchored slow-flapping ASCII-symbol butterflies with CV HUD
  - Mind-bending Eyelid-Shutter infinite loop (final frame matches frame 0 pixel-for-pixel)
  - Built-in procedural glass crack / shatter / portal foley SFX (works with zero external assets, or sync to any --audio track!)

Author: @larpmde (https://t.me/larpmde | https://www.tiktok.com/@larpmde)
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import tempfile
import time

import moderngl
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.io import wavfile
from scipy.ndimage import gaussian_filter1d

from ascii_butterflies import (
    build_ascii_butterfly_template,
    composite_ascii_butterfly_hud,
    eval_world_anchored_butterflies,
)
from eye_core import (
    BLUR_FS,
    BURST_PT_FS,
    DURATION,
    FLOOR_VS,
    FULLSCREEN_VS,
    LOOP_PORTAL_FS,
    MASTER_EYE_FS,
    MASTER_PORTAL_VS,
    N_FRAMES,
    SHARD_VS,
    SPEED_FS,
    SPEED_VS,
    T_CRACK_1,
    T_CRACK_3,
    T_CUTOFF,
    T_DROP,
    T_OPEN_START,
    T_SILENCE,
    UNIFIED_VEIL_VS,
    VEIL_FS,
    VID_H,
    VID_W,
    build_3d_shards,
    build_burst_particles,
    build_code_rain_streams,
    build_curved_eye_dome,
    build_glyph_atlas,
    build_master_cam_z_profile,
    build_portal_bridge_rain,
    clamp,
    evaluate_master_choreography,
    look_at_mat,
    perspective_mat,
    smootherstep,
    smoothstep,
)
from sfx_synth import build_sfx_track
from world_gen import FLOOR_Y, LOOP_Z, generate_ethereal_world

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
WORLD_CACHE = os.environ.get("SEKOLAH_EYE_CACHE") or os.path.join(SCRIPT_DIR, "world_cache.npz")
# Lite factor for low-power GPUs / small companion windows (1.0 = full engine density)
def _lite() -> float:
    try:
        return max(0.08, min(1.0, float(os.environ.get("SEKOLAH_EYE_LITE", "1"))))
    except ValueError:
        return 1.0
SS_FACTOR = 2

# Crisp ASCII grid (8x12px @ 1080p, 16x24px @ 2x SSAA)
ULTRA_ASCII_COLS = 135
ULTRA_ASCII_ROWS = 160


def build_synthetic_audio_envelopes() -> dict[str, np.ndarray]:
    """Built-in procedural audio envelopes matching the exact 22.0s dramatic arc (zero external files required!)."""
    t = np.arange(N_FRAMES, dtype=np.float32) / 60.0
    # Breakbeat panic build (0..6.0s) -> drop out (6.0..6.85s) -> silence (8.68..9.02s) -> heavy sustained sub-bass (9.02..22s)
    beat_env = (0.5 + 0.5 * np.sin(2.0 * math.pi * 2.8 * t)) ** 2
    pre_mask = (t < T_CUTOFF).astype(np.float32)
    decay_mask = np.clip((6.85 - t) / 0.85, 0.0, 1.0) * (t >= T_CUTOFF).astype(np.float32)
    drop_mask = np.clip((t - T_DROP) / 0.18, 0.0, 1.0)

    sub = (0.55 * beat_env * pre_mask + 0.35 * decay_mask + (0.85 + 0.25 * np.sin(t * 2.4)) * drop_mask).astype(np.float32)
    mid = (0.65 * (0.5 + 0.5 * np.sin(2.0 * math.pi * 5.6 * t)) * pre_mask + 0.60 * drop_mask).astype(np.float32)
    hi = (0.70 * (0.5 + 0.5 * np.cos(2.0 * math.pi * 11.2 * t)) * pre_mask + 0.35 * drop_mask).astype(np.float32)
    rms = np.clip(0.5 * sub + 0.3 * mid + 0.2 * hi, 0.0, 1.2).astype(np.float32)
    flux = np.maximum(0.0, np.diff(rms, prepend=rms[0]) * 5.0 + np.diff(hi, prepend=hi[0]) * 3.0)
    flux = np.clip(gaussian_filter1d(flux, sigma=0.7), 0.0, 1.4).astype(np.float32)
    return {"rms": rms, "sub": sub, "mid": mid, "hi": hi, "flux": flux}


def extract_audio_envelopes_from_file(audio_path: str, audio_start: float = 0.0) -> dict[str, np.ndarray]:
    """Decode any MP3/WAV/FLAC via FFmpeg and compute 60Hz sub/mid/hi/flux FFT envelopes."""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        tmp_wav = tf.name
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{max(0.0, audio_start):.3f}",
                "-t", f"{DURATION + 0.5:.3f}",
                "-i", audio_path,
                "-ar", "48000", "-ac", "1", tmp_wav,
            ],
            check=True,
        )
        sr, y = wavfile.read(tmp_wav)
    finally:
        if os.path.exists(tmp_wav):
            os.remove(tmp_wav)

    y = y.astype(np.float32) / 32768.0
    n_f = N_FRAMES
    rms = np.zeros(n_f, dtype=np.float32)
    sub = np.zeros(n_f, dtype=np.float32)
    mid = np.zeros(n_f, dtype=np.float32)
    hi = np.zeros(n_f, dtype=np.float32)

    win = 2048
    hann = np.hanning(win).astype(np.float32)
    freqs = np.fft.rfftfreq(win, 1.0 / sr)
    m_sub = (freqs >= 24.0) & (freqs < 130.0)
    m_mid = (freqs >= 300.0) & (freqs < 2800.0)
    m_hi = (freqs >= 3500.0) & (freqs < 13000.0)

    for i in range(n_f):
        c = int((i / 60.0) * sr)
        a = max(0, c - win // 2)
        b = a + win
        seg = y[a:b] if b <= len(y) else np.pad(y[a:], (0, max(0, b - len(y))))
        if len(seg) < win:
            seg = np.pad(seg, (0, win - len(seg)))
        rms[i] = float(np.sqrt(np.mean(seg * seg)))
        spec = np.abs(np.fft.rfft(seg * hann))
        sub[i] = float(np.mean(spec[m_sub]))
        mid[i] = float(np.mean(spec[m_mid]))
        hi[i] = float(np.mean(spec[m_hi]))

    def norm(arr: np.ndarray, p: float = 97.5, smooth: float = 1.1) -> np.ndarray:
        s = gaussian_filter1d(arr, sigma=smooth)
        scale = float(np.percentile(s, p)) + 1e-6
        return np.clip(s / scale, 0.0, 1.4).astype(np.float32)

    sub_n = norm(sub, 97.0, 1.2)
    mid_n = norm(mid, 97.0, 1.1)
    hi_n = norm(hi, 97.0, 0.9)
    rms_n = norm(rms, 97.0, 1.0)
    flux = np.maximum(0.0, np.diff(rms_n, prepend=rms_n[0]) * 4.5 + np.diff(hi_n, prepend=hi_n[0]) * 3.0)
    flux = np.clip(gaussian_filter1d(flux, sigma=0.7), 0.0, 1.5).astype(np.float32)
    return {"rms": rms_n, "sub": sub_n, "mid": mid_n, "hi": hi_n, "flux": flux}


def _has_nvenc() -> bool:
    """Detect whether FFmpeg supports NVIDIA GPU hardware encoding (h264_nvenc)."""
    try:
        res = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True, text=True, timeout=5,
        )
        return "h264_nvenc" in res.stdout
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 1. ULTRA-CRISP ASCII PASS SHADER (High-res mipmapped atlas + calmer stability)
# ---------------------------------------------------------------------------
ULTRA_ASCII_PASS_FS = """
#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_eye_tex;
uniform sampler2D u_atlas_tex;
uniform float u_time;
uniform float u_cols;
uniform float u_rows;
uniform float u_flux;
uniform float u_sub;
uniform float u_crack_grow;
uniform float u_shattered;
uniform float u_tear_t;
uniform float u_easter_egg;

float hash21(vec2 p) {
    p = fract(p * vec2(127.1, 311.7));
    p += dot(p, p + 19.19);
    return fract(p.x * p.y);
}

float sampleGlyph(float colIdx, float rowIdx, vec2 cellUV) {
    vec2 uv;
    uv.x = (colIdx + clamp(cellUV.x, 0.03, 0.97)) / 32.0;
    uv.y = (rowIdx + clamp(cellUV.y, 0.03, 0.97)) / 2.0;
    float raw = texture(u_atlas_tex, uv).r;
    return smoothstep(0.22, 0.58, raw);
}

void main() {
    vec2 grid = vec2(u_cols, u_rows);
    vec2 uv = v_uv;

    // Beat-synced horizontal glitch slice tears strictly on strong transients / shatter
    float rowId = floor(uv.y * u_rows);
    float sliceSeed = hash21(vec2(rowId, floor(u_time * 18.0)));
    float glitchAmt = u_flux * 0.34 + u_easter_egg * 0.72;
    float sliceTrig = step(0.968 - glitchAmt * 0.050, sliceSeed);
    float hShift = (hash21(vec2(rowId, floor(u_time * 18.0) + 7.0)) - 0.5) * 0.042 * sliceTrig * (0.35 + glitchAmt);
    uv.x = fract(uv.x + hShift);

    vec2 cellIdx = floor(uv * grid);
    vec2 cellUV = fract(uv * grid);
    vec2 cellCenterUV = (cellIdx + 0.5) / grid;

    // Crimson bloody tear code-infection
    float tearMask = 0.0;
    float tearHead = 0.0;
    float crumbleShift = 0.0;

    if (u_tear_t > 0.001) {
        float startV = 0.415;
        float dropDist = min(0.38, 0.165 * u_tear_t + 0.032 * u_tear_t * u_tear_t);
        float frontV = startV - dropDist;
        float dy = max(0.0, startV - cellCenterUV.y);

        float curve = -0.028 * pow(clamp(dy / 0.36, 0.0, 1.0), 1.35)
                    + sin(dy * 24.0) * 0.012 * smoothstep(0.0, 0.10, dy);
        float dx = abs(cellCenterUV.x - (0.448 + curve));

        float along = clamp(dy / max(dropDist, 0.001), 0.0, 1.0);
        float pool = exp(-pow(dy / 0.038, 2.0)) * 0.036;
        float bead = exp(-pow((along - 0.93) / 0.10, 2.0)) * 0.016;
        float localW = 0.014 * (0.55 + 0.45 * (1.0 - along)) + pool + bead;

        float colJit = (hash21(vec2(cellIdx.x, 13.0)) - 0.5) * 0.013;
        float inVert = step(frontV + colJit, cellCenterUV.y) * step(cellCenterUV.y, startV + 0.022);
        float inHorz = smoothstep(localW + 0.007, localW * 0.20, dx);

        tearMask = inVert * inHorz;
        tearHead = smoothstep(0.026, 0.003, abs(cellCenterUV.y - (frontV + colJit))) * inHorz * step(0.01, u_tear_t);

        float age = max(0.0, (cellCenterUV.y - frontV) / 0.165);
        crumbleShift = tearMask * min(0.055, age * 0.012 * hash21(cellIdx + 11.0));
    }

    vec2 sampleCellUV = clamp(cellCenterUV + vec2(0.0, crumbleShift), 0.0, 1.0);
    vec4 eyeSample = texture(u_eye_tex, sampleCellUV);
    vec4 rawEye = texture(u_eye_tex, v_uv);

    vec3 rgb = eyeSample.rgb;
    float fineSolid = rawEye.a;

    // Much calmer glyph stability (8Hz subtle shimmer instead of chaotic 16Hz jumping -> razor sharp in H.264!)
    float grain = (hash21(cellIdx + floor(u_time * 8.0)) - 0.5) * (0.022 + 0.068 * u_flux);
    float density = clamp(max(max(rgb.r, rgb.g), rgb.b) + grain, 0.0, 1.0);

    float rowBank = 1.0;
    float gIdx = floor(density * 25.99);
    float vis = step(0.088, density);

    if (tearMask > 0.22) {
        vis = 1.0;
        float tRand = hash21(cellIdx + floor(u_time * 10.0));
        gIdx = floor(mix(14.0, 25.0, clamp(0.42 + 0.58 * tRand + tearHead * 0.4, 0.0, 1.0)));
        if (tRand > 0.60) {
            rowBank = 0.0;
            gIdx = floor(hash21(cellIdx + 3.1 + floor(u_time * 8.0)) * 15.99);
        }
        vec3 tearCol = mix(vec3(0.82, 0.05, 0.12), vec3(1.52, 0.16, 0.26), clamp(0.45 + 0.55 * tRand + tearHead, 0.0, 1.0));
        tearCol = mix(tearCol, vec3(1.65, 0.78, 0.82), tearHead * 0.68);
        rgb = mix(rgb, tearCol, clamp(tearMask * 1.2, 0.0, 1.0));
    }

    // Easter-egg glyphs scaled to 135x160 grid
    if (u_easter_egg > 0.05) {
        int ix = int(cellIdx.x);
        int iy = int(cellIdx.y);
        if (iy == 100 && ix >= 25 && ix <= 28) {
            int w[4] = int[4](0, 1, 2, 3); // VOID
            rowBank = 0.0; gIdx = float(w[ix - 25]); vis = 1.0;
            rgb = mix(rgb, vec3(1.55, 0.20, 0.32), u_easter_egg);
        } else if (iy == 58 && ix >= 100 && ix <= 103) {
            int w[4] = int[4](4, 5, 6, 6); // NULL
            rowBank = 0.0; gIdx = float(w[ix - 100]); vis = 1.0;
            rgb = mix(rgb, vec3(1.55, 0.20, 0.32), u_easter_egg);
        } else if (iy == 111 && ix >= 91 && ix <= 94) {
            int w[4] = int[4](7, 8, 8, 10); // ERR!
            rowBank = 0.0; gIdx = float(w[ix - 91]); vis = 1.0;
            rgb = mix(rgb, vec3(1.55, 0.20, 0.32), u_easter_egg);
        }
    }

    float gAlpha = sampleGlyph(gIdx, rowBank, cellUV) * vis;

    // Slight silver-white core lift on bright glyphs so YUV 4:2:0 keeps edges laser-sharp!
    float lum = max(max(rgb.r, rgb.g), rgb.b);
    vec3 crispCol = mix(rgb, vec3(lum * 1.04, lum * 1.01, lum * 1.10), smoothstep(0.55, 1.05, lum) * 0.28);
    vec3 col = vec3(0.004, 0.003, 0.008) + crispCol * gAlpha * (1.08 + 0.14 * u_sub);

    col = mix(vec3(0.002, 0.001, 0.005), col, fineSolid);

    // Razor-thin glass bevel highlight along jagged cavity edge
    float holeEdge = smoothstep(0.18, 0.50, fineSolid) * smoothstep(0.82, 0.50, fineSolid);
    col += vec3(1.25, 1.15, 1.40) * holeEdge * u_shattered * 0.72;

    fragColor = vec4(col, fineSolid);
}
"""


# ---------------------------------------------------------------------------
# 2. UPGRADE #2: REALISTIC SHATTERED OBSIDIAN GLASS SHARDS (Razor-Thin Fresnel Bevel!)
# ---------------------------------------------------------------------------
ULTRA_SHARD_FS = """
#version 330 core
in vec2 v_uv;
in vec3 v_nrm;
in vec3 v_wpos;
in float v_edge;
in float v_depth;
out vec4 fragColor;

uniform sampler2D u_frozen_ascii;
uniform vec3 u_cam_pos;
uniform float u_shard_alpha;
uniform float u_sub;

void main() {
    if (u_shard_alpha <= 0.01) discard;
    vec3 texCol = texture(u_frozen_ascii, v_uv).rgb;
    vec3 V = normalize(u_cam_pos - v_wpos);
    vec3 N = normalize(v_nrm);
    if (!gl_FrontFacing) N = -N;

    // Dual directional studio reflections + sharp Fresnel grazing reflection
    vec3 L1 = normalize(vec3(0.45, 0.78, 0.85));
    vec3 L2 = normalize(vec3(-0.65, -0.35, -0.68));
    vec3 L3 = normalize(vec3(-0.20, 0.30, 0.94));
    float spec1 = pow(max(dot(reflect(-L1, N), V), 0.0), 48.0);
    float spec2 = pow(max(dot(reflect(-L2, N), V), 0.0), 26.0);
    float spec3 = pow(max(dot(reflect(-L3, N), V), 0.0), 14.0);
    float ndotv = abs(dot(N, V));
    float fres = pow(1.0 - ndotv, 3.0);

    // Razor-thin fractured glass bevel (replaces thick white sticker border!)
    float bevel = smoothstep(0.905, 0.992, v_edge);
    float hairline = smoothstep(0.962, 1.0, v_edge);

    // Smoked dark obsidian glass body carrying crisp frozen ASCII reflection
    vec3 glassTint = vec3(0.06, 0.04, 0.12) * (0.45 + 0.55 * fres);
    vec3 specCol = vec3(1.18, 1.16, 1.32) * (spec1 * 1.25 + spec3 * 0.22 + fres * 0.52)
                 + vec3(1.15, 0.18, 0.32) * (spec2 * 0.55);

    vec3 col = texCol * (0.94 + 0.22 * ndotv) + glassTint + specCol;

    // Angle-dependent crystalline glass bevel highlight (bright ONLY where light catches the edge!)
    float bevelLight = 0.16 + 0.84 * clamp(fres * 0.85 + spec1 * 1.2 + spec2 * 0.75 + spec3 * 0.45, 0.0, 1.15);
    vec3 bevelCol = mix(vec3(0.72, 0.66, 0.96), vec3(1.38, 1.35, 1.50), clamp(spec1 + fres, 0.0, 1.0));
    bevelCol = mix(bevelCol, vec3(1.35, 0.24, 0.40), spec2 * 0.48);

    col = mix(col, bevelCol * bevelLight * (1.0 + 0.15 * u_sub), bevel * 0.72);
    col += vec3(1.25, 1.22, 1.40) * hairline * (0.25 + 0.75 * bevelLight);

    float nearFade = smoothstep(0.18, 0.60, v_depth);
    fragColor = vec4(col, u_shard_alpha * nearFade * 0.94);
}
"""


# ---------------------------------------------------------------------------
# 3. UPGRADE #3: DISTANT GOTHIC CRYSTALLINE MONOLITH + ROSE WINDOW + GOD-RAYS
#    (Zero confetti noise, razor-sharp geometric focal landmark at the canyon vanishing point!)
# ---------------------------------------------------------------------------
MONOLITH_VS = """
#version 330 core
in vec2 in_xy; // [-1, 1] x [-1, 1]
out vec2 v_uv;
uniform mat4 u_mvp;
uniform vec3 u_center;
uniform vec2 u_size;
void main() {
    v_uv = in_xy;
    vec3 wpos = u_center + vec3(in_xy.x * u_size.x, in_xy.y * u_size.y, 0.0);
    gl_Position = u_mvp * vec4(wpos, 1.0);
}
"""

MONOLITH_FS = """
#version 330 core
in vec2 v_uv; // [-1, 1] x [-1, 1]
out vec4 fragColor;

uniform float u_time;
uniform float u_sub;
uniform float u_world_vis;

void main() {
    if (u_world_vis <= 0.005) discard;
    vec2 p = v_uv; // x in [-1, 1], y in [-1, 1]

    // 1. Subtle Vertical Silver-Violet Cathedral God-Rays rising into pitch-black sky
    float rayCore = exp(-abs(p.x) * 16.0) * smoothstep(-0.62, 0.88, p.y) * smoothstep(1.0, 0.30, p.y);
    float rayL = exp(-abs(p.x + 0.16) * 28.0) * smoothstep(-0.42, 0.78, p.y) * smoothstep(1.0, 0.22, p.y);
    float rayR = exp(-abs(p.x - 0.16) * 28.0) * smoothstep(-0.42, 0.78, p.y) * smoothstep(1.0, 0.22, p.y);
    float rays = (rayCore * 0.26 + (rayL + rayR) * 0.11) * (0.88 + 0.22 * u_sub);

    // Subtle horizontal scanline/dot filigree so monolith blends organically into the ASCII/point-cloud world!
    float scan = 0.76 + 0.24 * sin(p.y * 260.0);

    // 2. Distant Ethereal Gothic Rose-Window Halo (delicate recessed cathedral filigree, NOT a loud flat icon!)
    vec2 rc = vec2(p.x, (p.y - 0.08) * 1.42);
    float r = length(rc);
    float ang = atan(rc.y, rc.x);

    float ringOuter = exp(-pow((r - 0.185) / 0.0028, 2.0));
    float ringMid   = exp(-pow((r - 0.128) / 0.0022, 2.0));
    float ringInner = exp(-pow((r - 0.068) / 0.0020, 2.0));
    float spokes = pow(abs(cos(ang * 6.0 + u_time * 0.04)), 34.0) * smoothstep(0.045, 0.072, r) * smoothstep(0.192, 0.172, r);
    float petals = exp(-pow((r - (0.128 + 0.028 * cos(ang * 12.0 - u_time * 0.05))) / 0.0026, 2.0)) * smoothstep(0.04, 0.09, r);

    float rose = (ringOuter * 0.68 + ringMid * 0.42 + ringInner * 0.56 + spokes * 0.34 + petals * 0.30) * scan;
    float roseGlow = exp(-r * 9.5) * (0.34 + 0.20 * u_sub);

    // 3. Tall Ethereal Distant Gothic Spire Monolith receding into violet-obsidian mist
    float spireY = clamp((p.y + 0.66) / 1.18, 0.0, 1.0);
    float spireHalfW = 0.064 * pow(1.0 - spireY, 1.60) * step(-0.66, p.y) * step(p.y, 0.52);
    float dSpire = abs(p.x) - spireHalfW;
    float spireEdge = exp(-pow(dSpire / 0.0024, 2.0)) * step(-0.64, p.y) * step(p.y, 0.52) * scan;
    float spireSpine = exp(-pow(p.x / 0.0020, 2.0)) * smoothstep(-0.64, -0.18, p.y) * smoothstep(0.54, 0.40, p.y);
    float spireBody = smoothstep(0.004, -0.004, dSpire) * step(-0.64, p.y) * step(p.y, 0.52);

    // Soft glowing diamond heart inside the distant cathedral spire
    vec2 dc = vec2(p.x * 2.8, (p.y - 0.08) * 1.30);
    float dDiam = abs(dc.x) + abs(dc.y);
    float diamEdge = exp(-pow((dDiam - 0.125) / 0.0038, 2.0)) * scan;
    float diamCore = exp(-dDiam * 15.0) * (0.68 + 0.32 * u_sub);

    // Atmospheric distance mist softening the base into the obsidian horizon
    float mistFade = smoothstep(-0.68, -0.25, p.y);

    vec3 col = vec3(0.0);
    col += vec3(0.36, 0.24, 0.78) * rays;
    col += vec3(0.48, 0.30, 0.94) * roseGlow;
    col += vec3(0.76, 0.68, 1.06) * rose * (0.58 + 0.18 * u_sub);
    col = mix(col, vec3(0.04, 0.02, 0.10), spireBody * 0.72);
    col += vec3(0.84, 0.78, 1.12) * (spireEdge * 0.58 + spireSpine * 0.42) * mistFade;
    col += vec3(0.95, 0.86, 1.18) * diamEdge * 0.55;
    col += mix(vec3(0.96, 0.82, 1.28), vec3(1.22, 0.22, 0.44), 0.32 + 0.22 * u_sub) * diamCore;

    // Horizon mist feathering so quad edges are 100% invisible
    float edgeMask = smoothstep(1.0, 0.62, abs(p.x)) * smoothstep(1.0, 0.65, abs(p.y));
    float a = clamp(max(max(col.r, col.g), col.b) * 1.25, 0.0, 1.0) * edgeMask * u_world_vis;
    if (a < 0.004) discard;
    fragColor = vec4(col * edgeMask * u_world_vis, a);
}
"""


# ---------------------------------------------------------------------------
# 4. DARK WET OBSIDIAN MIRROR FLOOR (Kills blurry purple bottom wash!)
# ---------------------------------------------------------------------------
ULTRA_FLOOR_FS = """
#version 330 core
in vec3 v_wpos;
in float v_depth;
out vec4 fragColor;

uniform float u_time;
uniform float u_world_vis;
uniform float u_sub;

float hash21(vec2 p) {
    p = fract(p * vec2(127.1, 311.7));
    p += dot(p, p + 19.19);
    return fract(p.x * p.y);
}

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
        f.y
    );
}

void main() {
    vec2 uv = v_wpos.xz * vec2(0.40, 0.24);
    float n1 = noise(uv * 2.0);
    float ripple = sin(v_wpos.z * 2.4 + n1 * 3.8) * 0.5 + 0.5;

    float distF = clamp(v_depth / 52.0, 0.0, 1.0);
    // Sleek dark obsidian wet glass (much cleaner contrast & zero milky purple fog!)
    vec3 cNear = vec3(0.014, 0.008, 0.034) * (0.82 + 0.22 * ripple);
    vec3 cMid  = vec3(0.042, 0.024, 0.098) * (0.86 + 0.16 * n1);
    vec3 cFar  = vec3(0.082, 0.052, 0.185) * (0.88 + 0.14 * u_sub);

    vec3 col = mix(cNear, cMid, smoothstep(0.06, 0.58, distF));
    col = mix(col, cFar, smoothstep(0.62, 0.96, distF));

    // Crisp narrow specular aisle reflection of the distant monolith (zero hard Tron rails!)
    float aisleGlow = exp(-pow(v_wpos.x / 2.4, 2.0)) * (0.085 + 0.045 * ripple) * smoothstep(2.5, 16.0, v_depth);
    col += vec3(0.52, 0.38, 0.92) * aisleGlow;

    float fadeFar = smoothstep(52.0, 34.0, v_depth);
    fragColor = vec4(col * u_world_vis * fadeFar, u_world_vis * fadeFar);
}
"""


# ---------------------------------------------------------------------------
# 5. CRISP POINT-CLOUD SHADER (Sharp core + controlled lower-spire separation + SSAA scaling!)
# ---------------------------------------------------------------------------
ULTRA_WORLD_VS = """
#version 330 core
in vec3 in_pos;
in vec3 in_col;
in vec4 in_meta;

out vec3 v_col;
out float v_alpha;

uniform mat4 u_mvp;
uniform float u_tile_z;
uniform float u_time;
uniform float u_sub;
uniform float u_world_vis;
uniform float u_reflect;
uniform float u_floor_y;
uniform float u_ss;

void main() {
    float kind = in_meta.x;
    float sz = in_meta.y;
    float ph = in_meta.z;
    float reflFlag = in_meta.w;

    if (u_reflect > 0.5 && reflFlag < 0.5) {
        gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
        gl_PointSize = 0.0;
        v_col = vec3(0.0);
        v_alpha = 0.0;
        return;
    }

    vec3 p = in_pos;
    p.z += u_tile_z;

    if (kind > 1.5) {
        p.y -= mod(u_time * 0.24 + ph * 2.5, 1.4) * 0.22;
    } else if (kind > 0.5) {
        p.y += sin(u_time * 0.40 + ph * 10.0) * 0.03;
    }

    float hAbove = max(0.0, p.y - u_floor_y);
    if (u_reflect > 0.5) {
        p.y = u_floor_y - hAbove * 0.80;
        p.x += sin(p.z * 2.2 + u_time * 0.9) * (0.010 + 0.018 * hAbove);
    }

    vec4 clip = u_mvp * vec4(p, 1.0);
    gl_Position = clip;

    float dist = max(clip.w, 0.15);
    float nearFade = smoothstep(0.85, 3.10, dist);
    float farFade = smoothstep(40.0, 13.0, dist);

    // High-contrast Obsidian-Amethyst-Silver palette with crisp bright silver-white spire peaks (YUV 4:2:0 friendly!)
    float lum = dot(in_col, vec3(0.30, 0.50, 0.20));
    vec3 cObs  = vec3(0.16, 0.08, 0.36);
    vec3 cLav  = vec3(0.54, 0.40, 0.92);
    vec3 cIce  = vec3(1.06, 1.04, 1.14);
    vec3 cCrim = vec3(0.98, 0.18, 0.38);

    vec3 uniCol = mix(cObs, cLav, smoothstep(0.24, 0.74, lum));
    uniCol = mix(uniCol, cIce, smoothstep(0.68, 1.18, lum));
    float isPinkAccent = smoothstep(0.15, 0.36, in_col.r - in_col.g) * step(0.74, ph);
    uniCol = mix(uniCol, cCrim, isPinkAccent * 0.42);

    // Tame over-dense lower foothill blowout while keeping monumental spire presence!
    float heightBoost = 0.68 + 0.54 * smoothstep(0.0, 3.4, hAbove);
    float fogT = smoothstep(14.0, 40.0, dist);
    vec3 fogCol = vec3(0.28, 0.19, 0.52);
    vec3 col = mix(uniCol * 1.32 * heightBoost, fogCol * 0.58, fogT * 0.46);
    col *= (0.96 + 0.14 * u_sub);

    // Tighter, crisper point sizes (1.9..5.8px @ 1080p, scaled cleanly by u_ss!)
    float ptSz = clamp((14.2 / dist) * sz, 1.9, 5.8) * u_ss;
    gl_PointSize = (u_reflect > 0.5) ? clamp(ptSz * 1.08, 1.7 * u_ss, 6.0 * u_ss) : ptSz;

    float baseA = (kind > 1.5) ? 0.34 : ((kind > 0.5) ? 0.42 : 0.84);
    // Calm lower-base additive accumulation so bottom of frame stays sleek & crisp!
    baseA *= (0.56 + 0.44 * smoothstep(0.0, 2.0, hAbove));

    if (u_reflect > 0.5) {
        float reflDistFade = exp(-max(0.0, u_floor_y - p.y) * 0.52);
        baseA *= 0.24 * reflDistFade;
    }

    v_col = col;
    v_alpha = baseA * nearFade * farFade * u_world_vis;
}
"""

ULTRA_WORLD_PT_FS = """
#version 330 core
in vec3 v_col;
in float v_alpha;
out vec4 fragColor;
void main() {
    vec2 c = gl_PointCoord - 0.5;
    float d = length(c) * 2.0;
    if (d > 1.0) discard;
    // Crisp crystalline point core (replaces blurry Gaussian blob exp(-d*d*2.15)!)
    float core = 1.0 - smoothstep(0.32, 0.90, d);
    float glint = exp(-d * d * 5.2) * 0.35;
    float a = clamp(core * 0.84 + glint, 0.0, 1.0) * v_alpha;
    fragColor = vec4(v_col, a);
}
"""


# ---------------------------------------------------------------------------
# 6. ULTRA-CRISP 3D CODE-RAIN & ASCII BUTTERFLY SHADERS (Mipmapped 96x144 Atlas + SSAA!)
# ---------------------------------------------------------------------------
ULTRA_CODERAIN_VS = """
#version 330 core
in vec3 in_pos;
in vec3 in_col;
in vec4 in_meta;

out vec3 v_col;
out float v_alpha;
out float v_glyph;

uniform mat4 u_mvp;
uniform float u_tile_z;
uniform float u_time;
uniform float u_sub;
uniform float u_rain_vis;
uniform float u_floor_y;
uniform float u_ss;

void main() {
    float gBase = in_meta.x;
    float spd = in_meta.y * 0.76;
    float ph = in_meta.z;
    float sz = in_meta.w;

    vec3 p = in_pos;
    p.z += u_tile_z;

    float hSpan = 11.4;
    float yRel = mod((p.y - u_floor_y) - u_time * spd, hSpan);
    p.y = u_floor_y + yRel;

    vec4 clip = u_mvp * vec4(p, 1.0);
    gl_Position = clip;

    float dist = max(clip.w, 0.15);
    float nearFade = smoothstep(0.95, 2.60, dist);
    float farFade = smoothstep(25.0, 8.5, dist);
    float topFade = smoothstep(hSpan, hSpan - 1.2, yRel);
    float botFade = smoothstep(0.0, 0.65, yRel);

    gl_PointSize = clamp((162.0 / dist) * sz, 15.0, 48.0) * u_ss;

    float tick = floor(u_time * 1.6 + ph * 20.0);
    v_glyph = mod(gBase + tick, 19.0) + 7.0;

    // Slight silver-white luminance lift for YUV 4:2:0 sharpness
    float lum = max(max(in_col.r, in_col.g), in_col.b);
    vec3 col = mix(in_col, vec3(lum * 1.06, lum * 1.02, lum * 1.12), smoothstep(0.60, 1.35, lum) * 0.25);
    v_col = col * (1.04 + 0.14 * u_sub);
    v_alpha = 0.96 * nearFade * farFade * topFade * botFade * u_rain_vis;
}
"""

ULTRA_CODERAIN_FS = """
#version 330 core
in vec3 v_col;
in float v_alpha;
in float v_glyph;
out vec4 fragColor;

uniform sampler2D u_atlas_tex;

void main() {
    if (v_alpha <= 0.01) discard;
    vec2 cellUV = vec2(gl_PointCoord.x, 1.0 - gl_PointCoord.y);
    float mx = (cellUV.x - 0.5) * 1.48 + 0.5;
    if (mx < 0.03 || mx > 0.97) discard;

    vec2 uv;
    uv.x = (floor(v_glyph) + mx) / 32.0;
    uv.y = (1.0 + clamp(cellUV.y, 0.03, 0.97)) / 2.0;
    float rawG = texture(u_atlas_tex, uv).r;
    // Razor-sharp ink threshold on 96x144 mipmapped atlas (zero blurry gray halo!)
    float g = smoothstep(0.30, 0.56, rawG);
    if (g < 0.04) discard;
    fragColor = vec4(v_col, g * v_alpha);
}
"""

ULTRA_BF_VS = """
#version 330 core
in vec3 in_pos;
in vec3 in_col;
in vec4 in_meta;

out vec3 v_col;
out float v_alpha;
out float v_glyph;

uniform mat4 u_mvp;
uniform vec3 u_bf_pos;
uniform mat3 u_bf_rot;
uniform float u_bf_scale;
uniform float u_bf_flap;
uniform float u_bf_phase;
uniform float u_bf_vis;
uniform float u_time;
uniform float u_sub;
uniform float u_ss;

void main() {
    float side = in_meta.x;
    float flex = in_meta.y;
    float gIdx = in_meta.z;
    float sz   = in_meta.w;

    vec3 lp = in_pos;
    if (abs(side) > 0.1) {
        float sgn = sign(side);
        float a = u_bf_flap - flex * 0.22 * cos(u_bf_phase);
        float c = cos(a), s = sin(a);
        float ax = abs(lp.x);
        lp.x = sgn * (ax * c - lp.z * s);
        lp.z = ax * s + lp.z * c;
    }

    vec3 wpos = u_bf_pos + (u_bf_rot * (lp * u_bf_scale));
    vec4 clip = u_mvp * vec4(wpos, 1.0);
    gl_Position = clip;

    float dist = max(clip.w, 0.25);
    float nearFade = smoothstep(0.55, 1.85, dist);
    float farFade  = smoothstep(25.0, 14.0, dist);

    gl_PointSize = clamp((88.0 / dist) * sz, 7.0, 24.0) * u_ss;
    float shimmer = 0.94 + 0.10 * sin(u_time * 2.6 + gIdx * 7.3 + lp.x * 5.0) + 0.08 * u_sub;
    v_col = in_col * shimmer;
    v_glyph = gIdx;
    v_alpha = 0.96 * nearFade * farFade * u_bf_vis;
}
"""

ULTRA_BF_FS = """
#version 330 core
in vec3 v_col;
in float v_alpha;
in float v_glyph;
out vec4 fragColor;

uniform sampler2D u_atlas_tex;

void main() {
    if (v_alpha <= 0.01) discard;
    vec2 cellUV = vec2(gl_PointCoord.x, 1.0 - gl_PointCoord.y);
    float mx = (cellUV.x - 0.5) * 1.42 + 0.5;
    if (mx < 0.03 || mx > 0.97) discard;

    vec2 uv;
    uv.x = (floor(v_glyph) + mx) / 32.0;
    uv.y = (1.0 + clamp(cellUV.y, 0.03, 0.97)) / 2.0;
    float rawG = texture(u_atlas_tex, uv).r;
    float g = smoothstep(0.28, 0.55, rawG);
    if (g < 0.04) discard;
    fragColor = vec4(v_col, g * v_alpha);
}
"""

ULTRA_BURST_PT_VS = """
#version 330 core
in vec3 in_orig;
in vec3 in_vel;
in vec3 in_col;
in vec4 in_meta;

out vec3 v_col;
out float v_alpha;

uniform mat4 u_mvp;
uniform float u_shatter_t;
uniform float u_sub;
uniform float u_ss;

void main() {
    float kind = in_meta.x;
    float delay = in_meta.y;
    float sz = in_meta.z;
    float phase = in_meta.w;

    float dt = u_shatter_t - delay;
    if (dt <= 0.0) {
        gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
        gl_PointSize = 0.0;
        v_col = vec3(0.0);
        v_alpha = 0.0;
        return;
    }

    vec3 wpos;
    float alpha = 1.0;
    if (kind < 0.5) {
        float disp = (1.0 - exp(-3.1 * dt)) / 3.1 + 0.090 * dt;
        float drift = sin(u_shatter_t * 1.9 + phase * 31.0) * 0.045;
        wpos = in_orig + in_vel * disp * 0.72 + vec3(drift, cos(u_shatter_t * 1.5 + phase * 19.0) * 0.035, 0.0);
        alpha = smoothstep(0.0, 0.05, dt) * smoothstep(8.0, 4.0, dt);
        float glint = 0.72 + 0.52 * sin(u_shatter_t * 9.0 + phase * 55.0);
        v_col = in_col * glint * (1.0 + 0.25 * u_sub);
    } else {
        float g = -0.58;
        float tLoop = mod(dt, 3.0);
        wpos = in_orig + in_vel * tLoop + vec3(sin(tLoop * 5.0 + phase * 20.0) * 0.014, 0.5 * g * tLoop * tLoop, 0.0);
        alpha = smoothstep(0.0, 0.12, tLoop) * smoothstep(3.0, 2.0, tLoop);
        v_col = in_col * (1.06 + 0.26 * u_sub);
    }

    vec4 clip = u_mvp * vec4(wpos, 1.0);
    gl_Position = clip;
    float dist = max(clip.w, 0.15);
    gl_PointSize = clamp(sz * (2.4 / dist), 1.3, 10.0) * u_ss;
    v_alpha = alpha * smoothstep(0.18, 0.55, dist);
}
"""


# ---------------------------------------------------------------------------
# 7. HIGH-THRESHOLD BLOOM + ZERO-MUSH POST-PROCESS + GPU DOWNSCALE & CAS SHARPEN
# ---------------------------------------------------------------------------
ULTRA_BLOOM_EXTRACT_FS = """
#version 330 core
in vec2 v_uv;
out vec4 fragColor;
uniform sampler2D u_tex;
void main() {
    vec3 col = texture(u_tex, v_uv).rgb;
    float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
    // Higher threshold so ONLY real bright specular peaks bloom (zero hazy veil over whole image!)
    fragColor = vec4(col * smoothstep(0.76, 1.38, lum), 1.0);
}
"""

ULTRA_POST_FS = """
#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_scene;
uniform sampler2D u_bloom;
uniform sampler2D u_halo;
uniform float u_time;
uniform float u_ca;
uniform float u_flash;
uniform float u_speed_blur;
uniform float u_cam_blur;
uniform float u_edge_glow;
uniform float u_flare;
uniform float u_halo_amt;
uniform float u_glitch;
uniform float u_ascii_bridge;
uniform float u_sub_sustain;

vec3 aces(vec3 x) {
    return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

void main() {
    vec2 uv = v_uv;
    vec2 px = 1.0 / vec2(textureSize(u_scene, 0));

    // NO global u_bass_warp -> H.264 motion vectors stay 100% locked & razor-sharp!

    // 1. Crisp Glitches ONLY on real cracks & drop shatter
    float glitchCA = 0.0;
    if (u_glitch > 0.02) {
        float tTick = floor(u_time * 20.0);
        float band = floor(uv.y * 48.0);
        float bRand = hash21(vec2(band, tTick));
        float sliceOn = step(0.84 - u_glitch * 0.34, bRand);
        float shiftX = (hash11(band * 17.3 + tTick) - 0.5) * 0.028 * sliceOn * u_glitch;
        uv.x = clamp(uv.x + shiftX, 0.0, 1.0);
        glitchCA = (0.0028 + 0.0055 * sliceOn) * u_glitch;
    }

    vec2 centered = uv - 0.5;
    float r = length(centered);
    float r2 = r * r;

    // 2. Ultra-Clean Sampling: ZERO constant CA in center; speed-blur strictly at outer rim (r > 0.44)!
    vec3 col = vec3(0.0);
    float caTotal = u_ca * (0.18 + 1.15 * r2) + glitchCA;
    vec2 caDir = (glitchCA > 0.001) ? vec2(1.0, 0.15) : (centered / max(r, 1e-4));
    vec2 caOff = caDir * caTotal;

    if (u_speed_blur > 0.01 && r > 0.44) {
        float blurAmt = pow(clamp((r - 0.44) / 0.36, 0.0, 1.0), 1.9) * 0.014 * u_speed_blur;
        vec2 dir = centered / max(r, 1e-4);
        const int RTAPS = 5;
        float wTot = 0.0;
        for (int i = 0; i < RTAPS; i++) {
            float f = float(i) / float(RTAPS - 1);
            vec2 off = dir * (f * blurAmt);
            float w = 1.0 - f * 0.55;
            col += texture(u_scene, clamp(uv - off, 0.0, 1.0)).rgb * w;
            wTot += w;
        }
        col /= wTot;
        if (caTotal > 0.0004) {
            col.r = mix(col.r, texture(u_scene, clamp(uv + caOff, 0.0, 1.0)).r, 0.45);
            col.b = mix(col.b, texture(u_scene, clamp(uv - caOff, 0.0, 1.0)).b, 0.45);
        }
    } else if (u_cam_blur > 0.02) {
        float radPx = u_cam_blur * 3.0;
        vec3 acc = texture(u_scene, uv).rgb * 2.0;
        float wSum = 2.0;
        for (int i = 0; i < 8; i++) {
            float ang = float(i) * 0.78539816;
            vec2 off = vec2(cos(ang), sin(ang)) * px * radPx;
            acc += texture(u_scene, clamp(uv + off, 0.0, 1.0)).rgb;
            wSum += 1.0;
        }
        col = acc / wSum;
        if (caTotal > 0.0004) {
            col.r = mix(col.r, texture(u_scene, clamp(uv + caOff, 0.0, 1.0)).r, 0.50);
            col.b = mix(col.b, texture(u_scene, clamp(uv - caOff, 0.0, 1.0)).b, 0.50);
        }
    } else if (caTotal > 0.0003) {
        col = vec3(
            texture(u_scene, clamp(uv + caOff, 0.0, 1.0)).r,
            texture(u_scene, uv).g,
            texture(u_scene, clamp(uv - caOff, 0.0, 1.0)).b
        );
    } else {
        col = texture(u_scene, uv).rgb;
    }

    if (u_ascii_bridge > 0.01) {
        vec2 gCell = fract(uv * vec2(135.0, 160.0));
        float gridLine = smoothstep(0.06, 0.16, gCell.x) * smoothstep(0.06, 0.16, gCell.y);
        col *= mix(1.0, 0.88 + 0.14 * gridLine, u_ascii_bridge * 0.28);
    }

    // 3. Subtle Crisp Structural Edge Accent (tight 1px Sobel, never a fat blurry glow!)
    if (u_edge_glow > 0.01) {
        vec2 eStep = px * 2.0;
        float lL = dot(texture(u_scene, clamp(uv - vec2(eStep.x, 0.0), 0.0, 1.0)).rgb, vec3(0.3, 0.5, 0.2));
        float lR = dot(texture(u_scene, clamp(uv + vec2(eStep.x, 0.0), 0.0, 1.0)).rgb, vec3(0.3, 0.5, 0.2));
        float lD = dot(texture(u_scene, clamp(uv - vec2(0.0, eStep.y), 0.0, 1.0)).rgb, vec3(0.3, 0.5, 0.2));
        float lU = dot(texture(u_scene, clamp(uv + vec2(0.0, eStep.y), 0.0, 1.0)).rgb, vec3(0.3, 0.5, 0.2));
        float edge = length(vec2(lR - lL, lU - lD));
        float eMask = smoothstep(0.24, 0.78, edge);
        vec3 edgeCol = mix(vec3(0.70, 0.56, 1.18), vec3(1.05, 0.28, 0.58), clamp(u_glitch * 0.75, 0.0, 0.65));
        col += edgeCol * eMask * u_edge_glow * 0.14;
    }

    // 4. Controlled High-Threshold Bloom + Subtle Optical Halo
    vec3 coreBloom = texture(u_bloom, uv).rgb;
    vec3 wideHalo = texture(u_halo, uv).rgb;
    col += coreBloom * 0.22 + wideHalo * vec3(1.02, 0.76, 1.22) * (u_halo_amt * 0.45);

    // 5. Horizontal Anamorphic Lens Flare (strictly on cracks/drop + very whisper-light in flight)
    if (u_flare > 0.01) {
        vec3 streak = vec3(0.0);
        const int FTAPS = 6;
        for (int i = -FTAPS; i <= FTAPS; i++) {
            float fi = float(i) / float(FTAPS);
            vec2 sUV = vec2(clamp(uv.x + fi * 0.22, 0.0, 1.0), uv.y);
            vec3 sCol = texture(u_halo, sUV).rgb;
            float w = exp(-abs(fi) * 3.0);
            streak += max(sCol - vec3(0.24), vec3(0.0)) * w;
        }
        streak /= 4.2;
        vec3 anamCol = vec3(0.76, 0.60, 1.30) * (streak.r * 0.3 + streak.g * 0.3 + streak.b * 0.5);
        col += anamCol * u_flare * 0.36;

        float bladeY = exp(-abs(uv.y - 0.5) * 42.0) * exp(-abs(uv.x - 0.5) * 4.2);
        col += vec3(0.90, 0.76, 1.35) * bladeY * u_flare * (0.08 + 0.55 * u_flash);
    }

    float radialBurst = exp(-r2 * 7.2);
    col += vec3(1.28, 0.88, 1.10) * u_flash * radialBurst;

    // 6. Clean OLED Vignette (subtle bass breath, deep clean black edges)
    float bassVig = 1.0 - smoothstep(0.32, 0.90, r) * (0.24 * u_sub_sustain);
    col *= bassVig;

    // Clean Filmic ACES + deep OLED black floor
    col = aces(col * 1.14);
    col = max(col - vec3(0.010), vec3(0.0)) / 0.990;
    col = pow(clamp(col, 0.0, 1.0), vec3(0.95));
    fragColor = vec4(col, 1.0);
}
"""

# 2x2 Supersample Downscale + FidelityFX-Style Contrast Adaptive Sharpening (CAS)
ULTRA_DOWNSCALE_CAS_FS = """
#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_hi_tex;
uniform float u_sharp;
uniform float u_is_ss2;

vec3 sampleDown(vec2 uv) {
    if (u_is_ss2 < 0.5) {
        return texture(u_hi_tex, uv).rgb;
    }
    vec2 h = 0.5 / vec2(textureSize(u_hi_tex, 0));
    return 0.25 * (
        texture(u_hi_tex, uv + vec2(-h.x, -h.y)).rgb +
        texture(u_hi_tex, uv + vec2( h.x, -h.y)).rgb +
        texture(u_hi_tex, uv + vec2(-h.x,  h.y)).rgb +
        texture(u_hi_tex, uv + vec2( h.x,  h.y)).rgb
    );
}

void main() {
    vec2 outSz = (u_is_ss2 > 0.5) ? (vec2(textureSize(u_hi_tex, 0)) * 0.5) : vec2(textureSize(u_hi_tex, 0));
    vec2 px = 1.0 / outSz;
    vec3 e = sampleDown(v_uv);
    vec3 b = sampleDown(v_uv + vec2( 0.0, -px.y));
    vec3 d = sampleDown(v_uv + vec2(-px.x,  0.0));
    vec3 f = sampleDown(v_uv + vec2( px.x,  0.0));
    vec3 h = sampleDown(v_uv + vec2( 0.0,  px.y));

    // Contrast Adaptive Sharpening (avoids ringing on already-high-contrast edges!)
    vec3 mn = min(e, min(min(b, d), min(f, h)));
    vec3 mx = max(e, max(max(b, d), max(f, h)));
    vec3 amp = clamp(min(mn, 1.0 - mx) / max(mx, vec3(1e-4)), 0.0, 1.0);
    amp = sqrt(amp);
    float peak = -1.0 / mix(8.0, 5.0, clamp(u_sharp, 0.0, 1.0));
    vec3 w = amp * peak;

    vec3 outCol = (e + (b + d + f + h) * w) / (1.0 + 4.0 * w);
    fragColor = vec4(clamp(outCol, 0.0, 1.0), 1.0);
}
"""


# ---------------------------------------------------------------------------
# 8. UPGRADE #4: MINIMALIST TOUCHDESIGNER CV EYE TRACKING HUD (Links Part 1 & Part 2!)
# ---------------------------------------------------------------------------
_EYE_HUD_FONT_CACHE: dict[int, ImageFont.FreeTypeFont] = {}


def _get_eye_hud_font(size: int) -> ImageFont.FreeTypeFont:
    if size not in _EYE_HUD_FONT_CACHE:
        fnt = None
        for fp in (
            r"C:\Windows\Fonts\consola.ttf",
            r"C:\Windows\Fonts\cour.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/System/Library/Fonts/Menlo.ttc",
        ):
            if os.path.exists(fp):
                fnt = ImageFont.truetype(fp, size)
                break
        _EYE_HUD_FONT_CACHE[size] = fnt if fnt is not None else ImageFont.load_default()
    return _EYE_HUD_FONT_CACHE[size]


def composite_eye_cv_hud(frame_rgb_pil: Image.Image, t: float, ch: dict) -> Image.Image:
    """
    Ultra-thin 1px TouchDesigner CV tracking reticle on the eye (3.2s -> 9.20s):
      - Pure uncluttered eye at t=0.0..3.1s (preserves pixel-perfect clean loop!)
      - Tracks live eyeball saccades (yaw/pitch), lid squeeze occlusion, and pupil dilation
      - Glitches into `ERR // FRACTURE` during the 3-stage cracks (8.54s -> 9.02s)
      - Shatters/fades away immediately after T_DROP (9.02s -> 9.20s)
    """
    if t < 3.15 or t > T_DROP + 0.22:
        return frame_rgb_pil

    vis_in = smoothstep(3.15, 3.85, t)
    vis_out = 1.0 - smoothstep(T_DROP + 0.02, T_DROP + 0.20, t)
    hud_vis = vis_in * vis_out
    if hud_vis < 0.03:
        return frame_rgb_pil

    w, h = frame_rgb_pil.size
    ui_s = w / 1080.0
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = _get_eye_hud_font(max(10, int(round(17 * ui_s))))
    font_sm = _get_eye_hud_font(max(9, int(round(15 * ui_s))))

    # Approximate screen-space eye & pupil projection matching MASTER_EYE_FS (13-deg tilt + yaw/pitch)
    yaw = float(ch["yaw"])
    pitch = float(ch["pitch"])
    lid_open = float(ch["lid_open"])
    pupil_sc = float(ch["pupil_scale"])
    crack = float(ch["crack_grow"])
    glitch = float(ch["glitch"])

    # Camera zoom scale relative to Frame 0 (z=2.68, fov=48)
    cam_z = float(ch["cam_pos"][2])
    z_scale = clamp(2.68 / max(cam_z, 0.8), 0.90, 1.45) * ui_s

    # Pupil screen position (with subtle crack jitter)
    jit_x = math.sin(t * 97.0) * 14.0 * ui_s * glitch if glitch > 0.05 else 0.0
    jit_y = math.cos(t * 83.0) * 10.0 * ui_s * glitch if glitch > 0.05 else 0.0

    # Eye center is at (w/2, h/2), 13-deg tilted plane
    ang = math.radians(-13.0)
    dx_eye = yaw * 215.0 * z_scale
    dy_eye = -pitch * 215.0 * z_scale
    px = w * 0.5 + (dx_eye * math.cos(ang) - dy_eye * math.sin(ang)) + jit_x
    py = h * 0.5 + (dx_eye * math.sin(ang) + dy_eye * math.cos(ang)) + jit_y

    # Box sizes react organically to pupil constriction & eyelid closure!
    iris_r = (142.0 * (0.76 + 0.24 * pupil_sc)) * z_scale
    iris_h = max(14.0 * ui_s, iris_r * clamp(lid_open * 1.12, 0.14, 1.0))

    outer_w = 385.0 * z_scale
    outer_h = max(24.0 * ui_s, 218.0 * clamp(lid_open * 1.06, 0.18, 1.0) * z_scale)
    cx, cy = w * 0.5 + jit_x * 0.4, h * 0.5 + jit_y * 0.4

    alpha = max(0, min(230, int(hud_vis * 215)))
    is_err = crack > 0.05 or t >= T_CRACK_1
    red_col = (242, 34, 68, min(245, int(alpha * (1.15 if is_err else 0.95))))
    grey_col = (205, 200, 228, int(alpha * 0.65))
    scan_col = (195, 188, 225, int(alpha * 0.24))
    dot_col = (255, 58, 92, alpha) if is_err else (155, 245, 235, alpha)
    txt_col = (255, 95, 118, alpha) if is_err else (238, 234, 252, alpha)
    sh_col = (5, 2, 12, int(alpha * 0.88))

    # Faint full-width horizontal scanline through tracked pupil (matches butterfly HUD!)
    draw.line([(0, int(py)), (w, int(py))], fill=scan_col, width=1)
    draw.line([(int(px), int(cy - outer_h - 48)), (int(px), int(cy + outer_h + 48))], fill=(195, 188, 225, int(alpha * 0.18)), width=1)

    # Outer subtle corner-bracketed silver-grey eye tracker frame
    ox0, oy0 = int(cx - outer_w), int(cy - outer_h)
    ox1, oy1 = int(cx + outer_w), int(cy + outer_h)
    bl = 24
    for (xA, yA, dx, dy) in [
        (ox0, oy0, bl, bl),
        (ox1, oy0, -bl, bl),
        (ox0, oy1, bl, -bl),
        (ox1, oy1, -bl, -bl),
    ]:
        draw.line([(xA, yA), (xA + dx, yA)], fill=grey_col, width=1)
        draw.line([(xA, yA), (xA, yA + dy)], fill=grey_col, width=1)

    # Inner 1px crimson pupil/iris lock box
    ix0, iy0 = int(px - iris_r), int(py - iris_h)
    ix1, iy1 = int(px + iris_r), int(py + iris_h)
    draw.rectangle([ix0, iy0, ix1, iy1], outline=red_col, width=1)

    # Tiny center reticle dot
    draw.ellipse([px - 2.5, py - 2.5, px + 2.5, py + 2.5], fill=dot_col)

    # Clean minimal telemetry labels
    if is_err:
        stage = 3 if t >= T_CRACK_3 else (2 if t >= T_SILENCE else 1)
        top_lbl = f"ERR // FRACTURE_0{stage}"
        bot_lbl = f"INTEGRITY: {int(max(0, (1.0 - crack) * 100)):02d}%"
    elif lid_open < 0.18:
        top_lbl = "IRIS_LOCK // OCCLUDED"
        bot_lbl = f"x: {int(px)}  y: {int(py)}"
    else:
        top_lbl = f"PUPIL: {pupil_sc:.2f}  x:{int(px)} y:{int(py)}"
        bot_lbl = f"STRESS: {int(clamp(ch['panic'], 0.0, 1.0) * 100):02d}%"

    tb1 = draw.textbbox((0, 0), top_lbl, font=font)
    lw1, lh1 = tb1[2] - tb1[0], tb1[3] - tb1[1]
    tx1 = max(16, min(w - lw1 - 16, ox1 - lw1))
    ty1 = max(16, oy0 - lh1 - 12)
    pill_bg = (5, 2, 12, int(alpha * 0.84))
    draw.rectangle([tx1 - 6, ty1 - 3, tx1 + lw1 + 6, ty1 + lh1 + 5], fill=pill_bg, outline=(red_col if is_err else grey_col), width=1)
    draw.text((tx1, ty1), top_lbl, fill=txt_col, font=font)

    tb2 = draw.textbbox((0, 0), bot_lbl, font=font_sm)
    lw2, lh2 = tb2[2] - tb2[0], tb2[3] - tb2[1]
    tx2 = max(16, min(w - lw2 - 16, ox0))
    ty2 = min(h - lh2 - 16, oy1 + 12)
    draw.rectangle([tx2 - 6, ty2 - 3, tx2 + lw2 + 6, ty2 + lh2 + 5], fill=pill_bg)
    draw.text((tx2, ty2), bot_lbl, fill=grey_col if not is_err else txt_col, font=font_sm)

    return Image.alpha_composite(frame_rgb_pil.convert("RGBA"), overlay).convert("RGB")


# ---------------------------------------------------------------------------
# 9. ULTRA 2x-SSAA GPU RENDERER
# ---------------------------------------------------------------------------
class TikTokUltraRenderer:
    def __init__(self, out_w: int = VID_W, out_h: int = VID_H, ss: int = SS_FACTOR):
        self.out_w = out_w
        self.out_h = out_h
        self.ss = ss
        self.w = out_w * ss
        self.h = out_h * ss
        self.pt_scale = self.w / 1080.0
        self.aspect = self.h / float(self.w)

        self.ctx = moderngl.create_standalone_context()
        self.ctx.enable(moderngl.PROGRAM_POINT_SIZE)

        quad_vbo = self.ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], dtype=np.float32).tobytes())

        self.prog_eye = self.ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=MASTER_EYE_FS)
        self.prog_ascii = self.ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=ULTRA_ASCII_PASS_FS)
        self.prog_plane = self.ctx.program(vertex_shader=MASTER_PORTAL_VS, fragment_shader=LOOP_PORTAL_FS)
        self.prog_shard = self.ctx.program(vertex_shader=SHARD_VS, fragment_shader=ULTRA_SHARD_FS)
        self.prog_burst = self.ctx.program(vertex_shader=ULTRA_BURST_PT_VS, fragment_shader=BURST_PT_FS)

        self.prog_monolith = self.ctx.program(vertex_shader=MONOLITH_VS, fragment_shader=MONOLITH_FS)
        self.prog_floor = self.ctx.program(vertex_shader=FLOOR_VS, fragment_shader=ULTRA_FLOOR_FS)
        self.prog_world = self.ctx.program(vertex_shader=ULTRA_WORLD_VS, fragment_shader=ULTRA_WORLD_PT_FS)
        self.prog_veil = self.ctx.program(vertex_shader=UNIFIED_VEIL_VS, fragment_shader=VEIL_FS)
        self.prog_rain = self.ctx.program(vertex_shader=ULTRA_CODERAIN_VS, fragment_shader=ULTRA_CODERAIN_FS)
        self.prog_bf = self.ctx.program(vertex_shader=ULTRA_BF_VS, fragment_shader=ULTRA_BF_FS)
        self.prog_speed = self.ctx.program(vertex_shader=SPEED_VS, fragment_shader=SPEED_FS)

        self.prog_bloom_ext = self.ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=ULTRA_BLOOM_EXTRACT_FS)
        self.prog_blur = self.ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=BLUR_FS)
        self.prog_post = self.ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=ULTRA_POST_FS)
        self.prog_down = self.ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=ULTRA_DOWNSCALE_CAS_FS)

        self.vao_eye = self.ctx.simple_vertex_array(self.prog_eye, quad_vbo, "in_pos")
        self.vao_ascii = self.ctx.simple_vertex_array(self.prog_ascii, quad_vbo, "in_pos")
        self.vao_bloom_ext = self.ctx.simple_vertex_array(self.prog_bloom_ext, quad_vbo, "in_pos")
        self.vao_blur = self.ctx.simple_vertex_array(self.prog_blur, quad_vbo, "in_pos")
        self.vao_post = self.ctx.simple_vertex_array(self.prog_post, quad_vbo, "in_pos")
        self.vao_down = self.ctx.simple_vertex_array(self.prog_down, quad_vbo, "in_pos")
        self.vao_monolith = self.ctx.simple_vertex_array(self.prog_monolith, quad_vbo, "in_xy")

        # 2x Supersampled FBOs (2160x3840)
        self.tex_eye = self.ctx.texture((self.w, self.h), 4, dtype="f2")
        self.tex_eye.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.fbo_eye = self.ctx.framebuffer(color_attachments=[self.tex_eye])

        self.tex_ascii = self.ctx.texture((self.w, self.h), 4, dtype="f2")
        self.tex_ascii.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.tex_ascii.repeat_x = False
        self.tex_ascii.repeat_y = False
        self.fbo_ascii = self.ctx.framebuffer(color_attachments=[self.tex_ascii])

        self.tex_frozen = self.ctx.texture((self.w, self.h), 4, dtype="f2")
        self.tex_frozen.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.fbo_frozen = self.ctx.framebuffer(color_attachments=[self.tex_frozen])
        self.frozen_captured = False

        self.tex_scene = self.ctx.texture((self.w, self.h), 4, dtype="f2")
        self.tex_scene.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.tex_scene.repeat_x = False
        self.tex_scene.repeat_y = False
        self.depth_scene = self.ctx.depth_renderbuffer((self.w, self.h))
        self.fbo_scene = self.ctx.framebuffer(color_attachments=[self.tex_scene], depth_attachment=self.depth_scene)

        self.tex_post_hi = self.ctx.texture((self.w, self.h), 4, dtype="f2")
        self.tex_post_hi.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.tex_post_hi.repeat_x = False
        self.tex_post_hi.repeat_y = False
        self.fbo_post_hi = self.ctx.framebuffer(color_attachments=[self.tex_post_hi])

        # Bloom & Halo FBOs (at 1080x1920 & 540x960 -> matches exact physical blur radius!)
        bw, bh = self.out_w // 2, self.out_h // 2
        self.tex_bloom_a = self.ctx.texture((bw, bh), 4, dtype="f2")
        self.tex_bloom_a.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.tex_bloom_a.repeat_x = False
        self.tex_bloom_a.repeat_y = False
        self.fbo_bloom_a = self.ctx.framebuffer(color_attachments=[self.tex_bloom_a])

        self.tex_bloom_b = self.ctx.texture((bw, bh), 4, dtype="f2")
        self.tex_bloom_b.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.tex_bloom_b.repeat_x = False
        self.tex_bloom_b.repeat_y = False
        self.fbo_bloom_b = self.ctx.framebuffer(color_attachments=[self.tex_bloom_b])

        hw, hh = self.out_w // 4, self.out_h // 4
        self.tex_halo_a = self.ctx.texture((hw, hh), 4, dtype="f2")
        self.tex_halo_a.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.tex_halo_a.repeat_x = False
        self.tex_halo_a.repeat_y = False
        self.fbo_halo_a = self.ctx.framebuffer(color_attachments=[self.tex_halo_a])

        self.tex_halo_b = self.ctx.texture((hw, hh), 4, dtype="f2")
        self.tex_halo_b.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.tex_halo_b.repeat_x = False
        self.tex_halo_b.repeat_y = False
        self.fbo_halo_b = self.ctx.framebuffer(color_attachments=[self.tex_halo_b])

        # Final 1080x1920 RGB8 output FBO
        self.tex_out = self.ctx.texture((self.out_w, self.out_h), 3, dtype="f1")
        self.fbo_out = self.ctx.framebuffer(color_attachments=[self.tex_out])

        # HIGH-RES 96x144 CONSOLAS BOLD FONT ATLAS + MIPMAPS (zero blurry stretched glyphs!)
        atlas_arr = build_glyph_atlas(96, 144)
        self.tex_atlas = self.ctx.texture((atlas_arr.shape[1], atlas_arr.shape[0]), 1, data=atlas_arr.tobytes())
        self.tex_atlas.build_mipmaps()
        self.tex_atlas.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
        self.tex_atlas.repeat_x = False
        self.tex_atlas.repeat_y = False

        self.plane_h = 2.0 * 2.68 * math.tan(math.radians(48.0) * 0.5) * 1.004
        self.plane_w = self.plane_h * (self.out_w / float(self.out_h))
        dome_v, dome_i = build_curved_eye_dome(self.plane_w, self.plane_h, 36, 54)
        self.vbo_plane = self.ctx.buffer(dome_v.tobytes())
        self.ibo_plane = self.ctx.buffer(dome_i.tobytes())
        self.vao_plane = self.ctx.vertex_array(
            self.prog_plane, [(self.vbo_plane, "3f 2f", "in_pos", "in_uv")], index_buffer=self.ibo_plane
        )

        floor_v = np.array([-1.0, 0.0, 1.0, 0.0, -1.0, 1.0, 1.0, 1.0], dtype=np.float32)
        self.vbo_floor = self.ctx.buffer(floor_v.tobytes())
        self.vao_floor = self.ctx.vertex_array(self.prog_floor, [(self.vbo_floor, "2f", "in_xz")])

        shard_arr, _ = build_3d_shards(self.plane_w, self.plane_h)
        self.vbo_shards = self.ctx.buffer(shard_arr.tobytes())
        self.vao_shards = self.ctx.vertex_array(
            self.prog_shard,
            [(self.vbo_shards, "3f 3f 2f 3f 3f 3f 4f", "in_local", "in_normal", "in_uv", "in_center", "in_vel", "in_rot_axis", "in_meta")],
        )

        burst_arr = build_burst_particles(self.plane_w, self.plane_h)
        self.vbo_burst = self.ctx.buffer(burst_arr.tobytes())
        self.vao_burst = self.ctx.vertex_array(
            self.prog_burst, [(self.vbo_burst, "3f 3f 3f 4f", "in_orig", "in_vel", "in_col", "in_meta")]
        )

        # UPGRADE #3 + ANTI-CONFETTI DECIMATION:
        # 1) Strip out the muddy horizontal bridge-brush clouds blocking the center corridor
        #    (kind == 0 & refl == 0 & abs(x) < 2.2 & y > 1.7) so the canyon frames our Focal Monolith cleanly!
        # 2) Cleanly thin canopy & rain-curtain micro-dots so the sky stays pure crisp OLED black!
        world = generate_ethereal_world(WORLD_CACHE)
        rng_d = np.random.default_rng(777)
        pos = world["pt_pos"]
        meta = world["pt_meta"]
        kinds = meta[:, 0]
        refls = meta[:, 3]

        is_muddy_bridge = (kinds < 0.5) & (refls < 0.5) & (pos[:, 1] > 1.7) & (np.abs(pos[:, 0]) < 2.45)
        keep_prob = np.where(kinds < 0.5, 0.50, np.where(kinds < 1.5, 0.12, 0.09)) * _lite()
        keep_mask = (~is_muddy_bridge) & (rng_d.random(len(kinds)) < keep_prob)

        packed_pts = np.concatenate(
            [pos[keep_mask], world["pt_col"][keep_mask], meta[keep_mask]],
            axis=-1,
        ).astype(np.float32)
        self.vbo_world = self.ctx.buffer(packed_pts.tobytes())
        self.vao_world = self.ctx.vertex_array(self.prog_world, [(self.vbo_world, "3f 3f 4f", "in_pos", "in_col", "in_meta")])

        # Keep 65% of silky light-veils for cleaner cathedral slopes without haze buildup
        veils = world["veils"]
        n_vseg = len(veils) // 2
        v_keep = np.repeat(rng_d.random(n_vseg) < max(0.05, 0.65 * _lite()), 2)
        self.vbo_veils = self.ctx.buffer(veils[v_keep].tobytes())
        self.vao_veils = self.ctx.vertex_array(self.prog_veil, [(self.vbo_veils, "3f 3f 4f", "in_pos", "in_col", "in_meta")])

        # Sleek, sparse peripheral speed streaks (30% of original -> clean motion cues without codec clutter)
        sp = world["speed"].copy()
        n_seg = len(sp) // 2
        sp_keep = np.repeat(rng_d.random(n_seg) < max(0.05, 0.30 * _lite()), 2)
        sp = sp[sp_keep]
        sp[:, 3] *= 0.85
        sp[:, 4] *= 0.78
        sp[:, 5] = np.clip(sp[:, 5] * 1.12, 0.0, 1.15)
        self.vbo_speed = self.ctx.buffer(sp.tobytes())
        self.vao_speed = self.ctx.vertex_array(self.prog_speed, [(self.vbo_speed, "3f 3f 2f", "in_pos", "in_col", "in_meta")])

        # 420 bold, ultra-crisp 3D Code-Rain Columns (using 96x144 mipmapped atlas!)
        rain_arr = build_code_rain_streams(max(48, int(420 * _lite())), 15)
        self.vbo_rain = self.ctx.buffer(rain_arr.tobytes())
        self.vao_rain = self.ctx.vertex_array(self.prog_rain, [(self.vbo_rain, "3f 3f 4f", "in_pos", "in_col", "in_meta")])

        bridge_arr = build_portal_bridge_rain(max(24, int(140 * _lite())), 10)
        self.vbo_bridge_rain = self.ctx.buffer(bridge_arr.tobytes())
        self.vao_bridge_rain = self.ctx.vertex_array(self.prog_rain, [(self.vbo_bridge_rain, "3f 3f 4f", "in_pos", "in_col", "in_meta")])

        bf_tpl = build_ascii_butterfly_template()
        bf_packed = np.concatenate([bf_tpl["pos"], bf_tpl["col"], bf_tpl["meta"]], axis=-1).astype(np.float32)
        self.vbo_bf = self.ctx.buffer(bf_packed.tobytes())
        self.vao_bf = self.ctx.vertex_array(self.prog_bf, [(self.vbo_bf, "3f 3f 4f", "in_pos", "in_col", "in_meta")])

    def _set_u(self, prog, name: str, val):
        if name in prog:
            prog[name].value = val

    def _render_ascii_eye_params(self, fbo, t_anim, yaw, pitch, lid_open, squeeze, panic, pupil_scale, crack_grow, shattered, shutter_mode, sub, flux, tear_t, easter):
        self.fbo_eye.use()
        self.ctx.viewport = (0, 0, self.w, self.h)
        self.ctx.disable(moderngl.DEPTH_TEST)
        self.ctx.disable(moderngl.BLEND)
        self._set_u(self.prog_eye, "u_time", t_anim)
        self._set_u(self.prog_eye, "u_yaw", yaw)
        self._set_u(self.prog_eye, "u_pitch", pitch)
        self._set_u(self.prog_eye, "u_lid_open", lid_open)
        self._set_u(self.prog_eye, "u_squeeze", squeeze)
        self._set_u(self.prog_eye, "u_panic", panic)
        self._set_u(self.prog_eye, "u_pupil_scale", pupil_scale)
        self._set_u(self.prog_eye, "u_crack_grow", crack_grow)
        self._set_u(self.prog_eye, "u_shattered", shattered)
        self._set_u(self.prog_eye, "u_shutter_mode", shutter_mode)
        self._set_u(self.prog_eye, "u_sub", sub)
        self._set_u(self.prog_eye, "u_aspect", self.aspect)
        self.vao_eye.render(moderngl.TRIANGLE_STRIP)

        fbo.use()
        self.ctx.viewport = (0, 0, self.w, self.h)
        self.tex_eye.use(0)
        self.tex_atlas.use(1)
        self._set_u(self.prog_ascii, "u_eye_tex", 0)
        self._set_u(self.prog_ascii, "u_atlas_tex", 1)
        self._set_u(self.prog_ascii, "u_time", t_anim)
        self._set_u(self.prog_ascii, "u_cols", float(ULTRA_ASCII_COLS))
        self._set_u(self.prog_ascii, "u_rows", float(ULTRA_ASCII_ROWS))
        self._set_u(self.prog_ascii, "u_flux", flux)
        self._set_u(self.prog_ascii, "u_sub", sub)
        self._set_u(self.prog_ascii, "u_crack_grow", crack_grow)
        self._set_u(self.prog_ascii, "u_shattered", shattered)
        self._set_u(self.prog_ascii, "u_tear_t", tear_t)
        self._set_u(self.prog_ascii, "u_easter_egg", easter)
        self.vao_ascii.render(moderngl.TRIANGLE_STRIP)

    def _clean_choreography(self, t: float, audio, sub_sustain_arr, f60_idx: int, cam_z_prof, vel_prof, t_cross: float) -> dict:
        """Reuse exact timing & seamless loop from master choreography, stripping out high-freq codec-killing jitter."""
        ch = evaluate_master_choreography(t, audio, sub_sustain_arr, f60_idx, cam_z_prof, vel_prof, t_cross)

        # Strip out 41/47Hz sub_trem vibration during 3D world flight so H.264 motion estimation stays rock-solid!
        in_world = smoothstep(t_cross - 0.35, t_cross + 1.10, t) * (1.0 - smootherstep(19.65, 20.82, t))
        if in_world > 0.01:
            sub_trem = 0.0052 * ch["sub_s"] * in_world
            rem_x = math.sin(t * 47.0) * sub_trem
            rem_y = math.cos(t * 41.0) * sub_trem
            ch["cam_pos"] = ch["cam_pos"] - np.array([rem_x, rem_y, 0.0], dtype=np.float32)
            ch["cam_target"] = ch["cam_target"] - np.array([rem_x * 0.45, rem_y * 0.45, 0.0], dtype=np.float32)

        # Upgrade #2: slightly clearer/brighter portal interior inside broken pupil right after T_DROP!
        if t >= T_DROP and t < t_cross + 1.0:
            w_in = smoothstep(T_DROP, T_DROP + 0.32, t) * (0.56 + 0.44 * smootherstep(T_DROP + 0.30, t_cross + 0.85, t))
            w_out = 1.0 - smoothstep(20.68, 20.85, t)
            ch["world_vis"] = w_in * w_out

        # Anti-mush CA: ZERO constant CA in flight; crisp short burst ONLY on cracks & drop shatter!
        crack_jolt = 0.0
        for c_t in [T_CRACK_1, T_SILENCE, T_CRACK_3]:
            if t >= c_t and t < c_t + 0.14:
                crack_jolt = max(crack_jolt, math.exp(-(t - c_t) * 24.0))
        ca_clean = 0.0065 * crack_jolt
        if t >= T_DROP:
            ca_clean += 0.0135 * math.exp(-ch["shatter_t"] * 5.8)
        ch["ca"] = ca_clean

        # Tone down flare during calm flight so it doesn't fog the canyon
        flare_clean = 0.35 * crack_jolt
        if t >= T_DROP:
            flare_clean += 1.05 * math.exp(-ch["shatter_t"] * 4.2)
            flare_clean += 0.08 * ch["sub_s"] * in_world
        ch["flare"] = clamp(flare_clean, 0.0, 1.20)

        return ch

    def render_frame_at_time(
        self,
        t: float,
        audio,
        sub_sustain_arr,
        cam_z_prof,
        vel_prof,
        t_cross: float,
    ) -> Image.Image:
        t = float(t) % DURATION
        f60_idx = min(len(cam_z_prof) - 1, int(round(t * 60.0)))
        return self._render_at_t_and_idx(t, f60_idx, audio, sub_sustain_arr, cam_z_prof, vel_prof, t_cross)

    def render_frame_pil(
        self,
        f_idx: int,
        audio,
        sub_sustain_arr,
        cam_z_prof,
        vel_prof,
        t_cross: float,
        fps: int = 30,
    ) -> Image.Image:
        t = f_idx / float(fps)
        f60_idx = min(len(cam_z_prof) - 1, int(round(t * 60.0)))
        return self._render_at_t_and_idx(t, f60_idx, audio, sub_sustain_arr, cam_z_prof, vel_prof, t_cross)

    def _render_at_t_and_idx(
        self,
        t: float,
        f60_idx: int,
        audio,
        sub_sustain_arr,
        cam_z_prof,
        vel_prof,
        t_cross: float,
    ) -> Image.Image:
        ch = self._clean_choreography(t, audio, sub_sustain_arr, f60_idx, cam_z_prof, vel_prof, t_cross)

        if not self.frozen_captured and t >= T_DROP - 0.05:
            snap_idx = min(len(cam_z_prof) - 1, int((T_DROP - 0.01) * 60))
            ch_snap = self._clean_choreography(T_DROP - 0.01, audio, sub_sustain_arr, snap_idx, cam_z_prof, vel_prof, t_cross)
            self._render_ascii_eye_params(
                self.fbo_frozen, T_DROP - 0.01,
                ch_snap["yaw"], ch_snap["pitch"], ch_snap["lid_open"], ch_snap["squeeze"], ch_snap["panic"],
                ch_snap["pupil_scale"], ch_snap["crack_grow"], 0.0, 0.0, ch_snap["sub"], ch_snap["flux"],
                ch_snap["tear_t"], ch_snap["easter"],
            )
            self.frozen_captured = True

        if ch["start_plane_alpha"] > 0.005:
            self._render_ascii_eye_params(
                self.fbo_ascii, t,
                ch["yaw"], ch["pitch"], ch["lid_open"], ch["squeeze"], ch["panic"],
                ch["pupil_scale"], ch["crack_grow"], ch["shattered"], 0.0, ch["sub"], ch["flux"],
                ch["tear_t"], ch["easter"],
            )
        elif ch["end_plane_alpha"] > 0.005:
            t_end_anim = max(0.0, (t - 22.0) * (1.0 - smootherstep(21.02, 21.96, t)))
            end_flux = ch["flux"] * (1.0 - smootherstep(20.75, 21.50, t))
            end_sub = ch["sub"] * (1.0 - smootherstep(20.75, 21.50, t))
            self._render_ascii_eye_params(
                self.fbo_ascii, t_end_anim,
                0.0, 0.0, ch["end_lid_open"], ch["end_squeeze"], ch["end_panic"],
                1.0, 0.0, 0.0, ch["end_shutter_mode"], end_sub, end_flux,
                0.0, 0.0,
            )

        proj = perspective_mat(ch["fov"], self.out_w / float(self.out_h), 0.05, 96.0)
        view = look_at_mat(ch["cam_pos"], ch["cam_target"], ch["up_vec"])
        vp_row = (proj @ view).astype(np.float32)
        mvp = vp_row.T.astype(np.float32)

        butterflies = eval_world_anchored_butterflies(t, ch["cam_pos"], t_cross=t_cross) if ch["world_vis"] > 0.05 else []

        self.fbo_scene.use()
        self.ctx.viewport = (0, 0, self.w, self.h)
        self.ctx.clear(0.002, 0.001, 0.005, 1.0, depth=1.0)

        if ch["world_vis"] > 0.005:
            cam_z = float(ch["cam_pos"][2])
            base_tile = math.floor(cam_z / LOOP_Z) * LOOP_Z
            tile_offsets = [base_tile, base_tile - LOOP_Z]

            # Clean pitch-black obsidian void down the center of the Gothic canyon (monolith removed)
            self.ctx.disable(moderngl.DEPTH_TEST)
            self.ctx.enable(moderngl.BLEND)

            # 2. Dark Wet Obsidian Mirror Floor
            self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA)
            self.prog_floor["u_mvp"].write(mvp.tobytes())
            self._set_u(self.prog_floor, "u_cam_z", cam_z)
            self._set_u(self.prog_floor, "u_floor_y", FLOOR_Y)
            self._set_u(self.prog_floor, "u_time", t)
            self._set_u(self.prog_floor, "u_world_vis", ch["world_vis"])
            self._set_u(self.prog_floor, "u_sub", ch["sub_s"])
            self.vao_floor.render(moderngl.TRIANGLE_STRIP)

            # 3. Crisp Controlled Spire Reflections
            self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE)
            self.prog_world["u_mvp"].write(mvp.tobytes())
            self._set_u(self.prog_world, "u_time", t)
            self._set_u(self.prog_world, "u_sub", ch["sub_s"])
            self._set_u(self.prog_world, "u_world_vis", ch["world_vis"])
            self._set_u(self.prog_world, "u_floor_y", FLOOR_Y)
            self._set_u(self.prog_world, "u_ss", float(self.pt_scale))
            self._set_u(self.prog_world, "u_reflect", 1.0)
            for tz in tile_offsets:
                self._set_u(self.prog_world, "u_tile_z", tz)
                self.vao_world.render(moderngl.POINTS)

            # 4. Silky Gothic Light Veils
            self.ctx.line_width = 1.6
            self.prog_veil["u_mvp"].write(mvp.tobytes())
            self._set_u(self.prog_veil, "u_time", t)
            self._set_u(self.prog_veil, "u_sub", ch["sub_s"])
            self._set_u(self.prog_veil, "u_world_vis", ch["world_vis"] * 0.72)
            for tz in tile_offsets:
                self._set_u(self.prog_veil, "u_tile_z", tz)
                self.vao_veils.render(moderngl.LINES)

            # 5. Crisp Gothic Point-Cloud Spires
            self._set_u(self.prog_world, "u_reflect", 0.0)
            for tz in tile_offsets:
                self._set_u(self.prog_world, "u_tile_z", tz)
                self.vao_world.render(moderngl.POINTS)

            # 6. Razor-Sharp 3D Consolas Code Rain (96x144 mipmapped atlas!)
            self.tex_atlas.use(0)
            self._set_u(self.prog_rain, "u_atlas_tex", 0)
            self.prog_rain["u_mvp"].write(mvp.tobytes())
            self._set_u(self.prog_rain, "u_time", t)
            self._set_u(self.prog_rain, "u_sub", ch["sub_s"])
            self._set_u(self.prog_rain, "u_rain_vis", ch["world_vis"])
            self._set_u(self.prog_rain, "u_floor_y", FLOOR_Y)
            self._set_u(self.prog_rain, "u_ss", float(self.pt_scale))
            for tz in tile_offsets:
                self._set_u(self.prog_rain, "u_tile_z", tz)
                self.vao_rain.render(moderngl.POINTS)

            # 7. World-Anchored 3D ASCII Butterflies
            if butterflies:
                self.tex_atlas.use(0)
                self._set_u(self.prog_bf, "u_atlas_tex", 0)
                self.prog_bf["u_mvp"].write(mvp.tobytes())
                self._set_u(self.prog_bf, "u_time", t)
                self._set_u(self.prog_bf, "u_sub", ch["sub_s"])
                self._set_u(self.prog_bf, "u_ss", float(self.pt_scale))
                for bf in butterflies:
                    self._set_u(self.prog_bf, "u_bf_pos", tuple(bf["pos"].tolist()))
                    self.prog_bf["u_bf_rot"].write(bf["rot"].T.astype(np.float32).tobytes())
                    self._set_u(self.prog_bf, "u_bf_scale", bf["scale"])
                    self._set_u(self.prog_bf, "u_bf_flap", bf["flap"])
                    self._set_u(self.prog_bf, "u_bf_phase", bf["flap_phase"])
                    self._set_u(self.prog_bf, "u_bf_vis", bf["vis"] * ch["world_vis"])
                    self.vao_bf.render(moderngl.POINTS)

            # 8. Sleek Sparse Peripheral Speed Streaks
            if ch["speed_fx"] > 0.01:
                self.ctx.line_width = 1.4
                self.prog_speed["u_mvp"].write(mvp.tobytes())
                self._set_u(self.prog_speed, "u_speed_vis", ch["speed_fx"] * ch["world_vis"] * 0.55)
                self._set_u(self.prog_speed, "u_sub", ch["sub_s"])
                for tz in tile_offsets:
                    self._set_u(self.prog_speed, "u_tile_z", tz)
                    self.vao_speed.render(moderngl.LINES)

        if ch["start_plane_alpha"] > 0.005:
            self.ctx.enable(moderngl.DEPTH_TEST)
            self.ctx.enable(moderngl.BLEND)
            self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA)
            self.tex_ascii.use(0)
            self._set_u(self.prog_plane, "u_ascii_tex", 0)
            self.prog_plane["u_mvp"].write(mvp.tobytes())
            self._set_u(self.prog_plane, "u_z_offset", 0.0)
            self._set_u(self.prog_plane, "u_dome_curve", smootherstep(6.5, 9.2, t))
            self._set_u(self.prog_plane, "u_plane_alpha", ch["start_plane_alpha"])
            self._set_u(self.prog_plane, "u_shattered", ch["shattered"])
            self._set_u(self.prog_plane, "u_end_oval_mask", 0.0)
            self.vao_plane.render(moderngl.TRIANGLES)

        if ch["end_plane_alpha"] > 0.005:
            self.ctx.disable(moderngl.DEPTH_TEST)
            self.ctx.enable(moderngl.BLEND)
            self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA)
            proj_eyelid = perspective_mat(48.0, self.out_w / float(self.out_h), 0.05, 96.0)
            view_eyelid = look_at_mat(
                np.array([0.0, 0.0, 2.68], dtype=np.float32),
                np.array([0.0, 0.0, -7.32], dtype=np.float32),
                np.array([0.0, 1.0, 0.0], dtype=np.float32),
            )
            mvp_eyelid = (proj_eyelid @ view_eyelid).T.astype(np.float32)
            self.tex_ascii.use(0)
            self._set_u(self.prog_plane, "u_ascii_tex", 0)
            self.prog_plane["u_mvp"].write(mvp_eyelid.tobytes())
            self._set_u(self.prog_plane, "u_z_offset", 0.0)
            self._set_u(self.prog_plane, "u_dome_curve", 0.0)
            self._set_u(self.prog_plane, "u_plane_alpha", ch["end_plane_alpha"])
            self._set_u(self.prog_plane, "u_shattered", 0.0)
            self._set_u(self.prog_plane, "u_end_oval_mask", 0.0)
            self.vao_plane.render(moderngl.TRIANGLES)

        if ch["bridge_rain_vis"] > 0.01:
            self.ctx.enable(moderngl.DEPTH_TEST)
            self.ctx.depth_mask = False
            self.ctx.enable(moderngl.BLEND)
            self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE)
            self.tex_atlas.use(0)
            self._set_u(self.prog_rain, "u_atlas_tex", 0)
            self.prog_rain["u_mvp"].write(mvp.tobytes())
            self._set_u(self.prog_rain, "u_time", t)
            self._set_u(self.prog_rain, "u_sub", ch["sub_s"])
            self._set_u(self.prog_rain, "u_rain_vis", ch["bridge_rain_vis"] * 0.88)
            self._set_u(self.prog_rain, "u_floor_y", -2.2)
            self._set_u(self.prog_rain, "u_tile_z", 0.0)
            self._set_u(self.prog_rain, "u_ss", float(self.pt_scale))
            self.vao_bridge_rain.render(moderngl.POINTS)
            self.ctx.depth_mask = True

        if ch["shard_alpha"] > 0.005 and self.frozen_captured:
            self.ctx.enable(moderngl.DEPTH_TEST)
            self.ctx.enable(moderngl.BLEND)
            self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA)
            self.tex_frozen.use(0)
            self._set_u(self.prog_shard, "u_frozen_ascii", 0)
            self.prog_shard["u_mvp"].write(mvp.tobytes())
            self._set_u(self.prog_shard, "u_cam_pos", tuple(ch["cam_pos"].tolist()))
            self._set_u(self.prog_shard, "u_shatter_t", ch["shatter_t"])
            self._set_u(self.prog_shard, "u_shard_alpha", ch["shard_alpha"])
            self._set_u(self.prog_shard, "u_sub", ch["sub"])
            self.vao_shards.render(moderngl.TRIANGLES)

        if ch["shatter_t"] > 0.001 and ch["shatter_t"] < 6.5:
            self.ctx.disable(moderngl.DEPTH_TEST)
            self.ctx.enable(moderngl.BLEND)
            self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE)
            self.prog_burst["u_mvp"].write(mvp.tobytes())
            self._set_u(self.prog_burst, "u_shatter_t", ch["shatter_t"])
            self._set_u(self.prog_burst, "u_sub", ch["sub"])
            self._set_u(self.prog_burst, "u_ss", float(self.pt_scale))
            self.vao_burst.render(moderngl.POINTS)

        # Stage 1 High-Threshold Bloom
        bw, bh = self.out_w // 2, self.out_h // 2
        self.fbo_bloom_a.use()
        self.ctx.viewport = (0, 0, bw, bh)
        self.ctx.disable(moderngl.DEPTH_TEST)
        self.ctx.disable(moderngl.BLEND)
        self.tex_scene.use(0)
        self._set_u(self.prog_bloom_ext, "u_tex", 0)
        self.vao_bloom_ext.render(moderngl.TRIANGLE_STRIP)

        for _ in range(2):
            self.fbo_bloom_b.use()
            self.tex_bloom_a.use(0)
            self._set_u(self.prog_blur, "u_tex", 0)
            self._set_u(self.prog_blur, "u_dir", (1.0 / bw, 0.0))
            self.vao_blur.render(moderngl.TRIANGLE_STRIP)

            self.fbo_bloom_a.use()
            self.tex_bloom_b.use(0)
            self._set_u(self.prog_blur, "u_tex", 0)
            self._set_u(self.prog_blur, "u_dir", (0.0, 1.0 / bh))
            self.vao_blur.render(moderngl.TRIANGLE_STRIP)

        hw, hh = self.out_w // 4, self.out_h // 4
        self.fbo_halo_a.use()
        self.ctx.viewport = (0, 0, hw, hh)
        self.tex_bloom_a.use(0)
        self._set_u(self.prog_blur, "u_tex", 0)
        self._set_u(self.prog_blur, "u_dir", (1.6 / hw, 0.0))
        self.vao_blur.render(moderngl.TRIANGLE_STRIP)

        for step_m in (1.5, 2.5):
            self.fbo_halo_b.use()
            self.tex_halo_a.use(0)
            self._set_u(self.prog_blur, "u_tex", 0)
            self._set_u(self.prog_blur, "u_dir", (0.0, step_m / hh))
            self.vao_blur.render(moderngl.TRIANGLE_STRIP)

            self.fbo_halo_a.use()
            self.tex_halo_b.use(0)
            self._set_u(self.prog_blur, "u_tex", 0)
            self._set_u(self.prog_blur, "u_dir", (step_m / hw, 0.0))
            self.vao_blur.render(moderngl.TRIANGLE_STRIP)

        # Stage 2 Post-Process at full 2x SSAA (2160x3840)
        self.fbo_post_hi.use()
        self.ctx.viewport = (0, 0, self.w, self.h)
        self.tex_scene.use(0)
        self.tex_bloom_a.use(1)
        self.tex_halo_a.use(2)
        self._set_u(self.prog_post, "u_scene", 0)
        self._set_u(self.prog_post, "u_bloom", 1)
        self._set_u(self.prog_post, "u_halo", 2)
        self._set_u(self.prog_post, "u_time", t)
        self._set_u(self.prog_post, "u_ca", ch["ca"])
        self._set_u(self.prog_post, "u_flash", ch["flash"])
        self._set_u(self.prog_post, "u_speed_blur", ch["speed_fx"] * 0.35)
        self._set_u(self.prog_post, "u_cam_blur", ch["cam_blur"] * 0.65)
        self._set_u(self.prog_post, "u_edge_glow", ch["edge_glow"])
        self._set_u(self.prog_post, "u_flare", ch["flare"])
        self._set_u(self.prog_post, "u_halo_amt", ch["halo_amt"])
        self._set_u(self.prog_post, "u_glitch", ch["glitch"])
        self._set_u(self.prog_post, "u_ascii_bridge", ch["ascii_bridge"])
        self._set_u(self.prog_post, "u_sub_sustain", ch["sub_s"])
        self.vao_post.render(moderngl.TRIANGLE_STRIP)

        # Stage 3 Clean GPU 2x2 Supersample Downscale + CAS Sharpening -> 1080x1920!
        self.fbo_out.use()
        self.ctx.viewport = (0, 0, self.out_w, self.out_h)
        self.tex_post_hi.use(0)
        self._set_u(self.prog_down, "u_hi_tex", 0)
        self._set_u(self.prog_down, "u_sharp", 0.36)
        self._set_u(self.prog_down, "u_is_ss2", 1.0 if self.ss >= 2 else 0.0)
        self.vao_down.render(moderngl.TRIANGLE_STRIP)

        raw = self.fbo_out.read(components=3, alignment=1)
        pil_img = Image.frombytes("RGB", (self.out_w, self.out_h), raw).transpose(Image.FLIP_TOP_BOTTOM)

        # Upgrade #4: Minimalist CV Eye Tracking HUD (3.2s -> 9.20s)
        if 3.15 <= t <= T_DROP + 0.22:
            pil_img = composite_eye_cv_hud(pil_img, t, ch)

        # World-Anchored ASCII Butterfly CV HUD
        if butterflies and t < 19.35:
            pil_img = composite_ascii_butterfly_hud(pil_img, butterflies, vp_row, fade_mult=ch["world_vis"])

        return pil_img

    def release(self):
        self.ctx.release()




def render_preview(audio: dict[str, np.ndarray], ssaa: int = 2, out_dir: str = SCRIPT_DIR):
    """Render 4 hero 1080x1920 keyframes + a combined 4-panel preview_strip.png in ~2 seconds."""
    sub_sustain_arr = gaussian_filter1d(audio["sub"], sigma=10.0).astype(np.float32)
    cam_z_prof, vel_prof, t_cross = build_master_cam_z_profile(audio)
    renderer = TikTokUltraRenderer(VID_W, VID_H, ssaa)
    fps = 30
    try:
        key_specs = [
            ("preview_01_eye_cv_hud.png", int(round(8.72 * fps))),
            ("preview_02_glass_shatter.png", int(round(9.17 * fps))),
            ("preview_03_canyon_focal.png", int(round(14.47 * fps))),
            ("preview_04_eyelid_shutter.png", int(round(20.17 * fps))),
        ]
        # Capture frozen eye texture right before T_DROP
        _ = renderer.render_frame_pil(int(round((T_DROP - 0.03) * fps)), audio, sub_sustain_arr, cam_z_prof, vel_prof, t_cross, fps=fps)

        thumbs = []
        for fname, f_idx in key_specs:
            im = renderer.render_frame_pil(f_idx, audio, sub_sustain_arr, cam_z_prof, vel_prof, t_cross, fps=fps)
            out_p = os.path.join(out_dir, fname)
            im.save(out_p)
            print(f"Saved preview frame -> {out_p} (t={f_idx / fps:.2f}s)", flush=True)
            thumbs.append(im.resize((540, 960), Image.Resampling.LANCZOS))

        strip = Image.new("RGB", (540 * 4, 960), (0, 0, 0))
        for i, th in enumerate(thumbs):
            strip.paste(th, (i * 540, 0))
        strip_p = os.path.join(out_dir, "preview_strip.png")
        strip.save(strip_p)
        print(f"Saved 4-panel strip -> {strip_p}", flush=True)
    finally:
        renderer.release()


def render_video(
    audio: dict[str, np.ndarray],
    out_mp4: str,
    fps: int = 30,
    ssaa: int = 2,
    music_path: str | None = None,
    audio_start: float = 0.0,
    no_audio: bool = False,
):
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("FFmpeg not found on PATH. Install FFmpeg to export MP4 (or use --preview for PNG stills).")

    n_frames = int(round(DURATION * fps))
    sub_sustain_arr = gaussian_filter1d(audio["sub"], sigma=10.0).astype(np.float32)
    cam_z_prof, vel_prof, t_cross = build_master_cam_z_profile(audio)

    sfx_wav = None
    if not no_audio:
        sfx_wav = os.path.join(SCRIPT_DIR, "_render_audio_48k.wav")
        build_sfx_track(sfx_wav, music_path=music_path, audio_start=audio_start)

    use_nvenc = _has_nvenc()
    encoder_name = "h264_nvenc (GPU)" if use_nvenc else "libx264 (CPU fallback)"
    print(f"Rendering {n_frames} frames @ {fps}fps | {VID_W}x{VID_H} ({ssaa}x SSAA) | Encoder: {encoder_name}", flush=True)

    renderer = TikTokUltraRenderer(VID_W, VID_H, ssaa)
    gop = str(fps * 2)

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{VID_W}x{VID_H}", "-r", str(fps),
        "-i", "-",
    ]
    if sfx_wav:
        cmd += ["-i", sfx_wav, "-map", "0:v:0", "-map", "1:a:0"]
    else:
        cmd += ["-map", "0:v:0"]

    if use_nvenc:
        cmd += [
            "-c:v", "h264_nvenc", "-preset", "p6", "-tune", "hq",
            "-rc", "vbr", "-cq", "18", "-b:v", "0",
            "-maxrate", "16M", "-bufsize", "32M",
            "-g", gop, "-pix_fmt", "yuv420p", "-profile:v", "high",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        ]
    else:
        cmd += [
            "-c:v", "libx264", "-preset", "slow", "-crf", "16",
            "-maxrate", "14M", "-bufsize", "28M",
            "-g", gop, "-keyint_min", gop, "-sc_threshold", "0",
            "-x264-params", "aq-mode=3:aq-strength=1.05:deblock=-2,-2:bframes=2:ref=4",
            "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        ]

    if sfx_wav:
        cmd += ["-c:a", "aac", "-profile:a", "aac_low", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-shortest"]
    cmd += ["-movflags", "+faststart", out_mp4]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    t0 = time.perf_counter()
    try:
        for f_idx in range(n_frames):
            im = renderer.render_frame_pil(f_idx, audio, sub_sustain_arr, cam_z_prof, vel_prof, t_cross, fps=fps)
            proc.stdin.write(im.tobytes())
            if (f_idx + 1) % max(1, n_frames // 10) == 0 or f_idx == n_frames - 1:
                el = time.perf_counter() - t0
                print(
                    f"Frame {f_idx + 1:4d}/{n_frames} ({100.0 * (f_idx + 1) / n_frames:5.1f}%) | {(f_idx + 1) / max(el, 1e-3):5.1f} fps",
                    flush=True,
                )
    finally:
        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="replace")
        ret = proc.wait()
        renderer.release()
        if sfx_wav and os.path.exists(sfx_wav):
            os.remove(sfx_wav)
        if ret != 0:
            raise RuntimeError(f"FFmpeg failed ({ret}):\n{stderr}")

    size_mb = os.path.getsize(out_mp4) / (1024 * 1024)
    print(f"DONE! Rendered -> {out_mp4} ({size_mb:.2f} MB)", flush=True)


def run_live(
    audio: dict[str, np.ndarray],
    win_w: int = 540,
    win_h: int = 960,
    ssaa: int = 1,
    music_path: str | None = None,
    audio_start: float = 0.0,
    no_audio: bool = False,
):
    """Real-time interactive GPU playback window (pygame + ModernGL, zero FFmpeg needed!)."""
    try:
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        import pygame
    except ImportError:
        raise RuntimeError("pygame is required for live window mode. Run: pip install pygame")

    sub_sustain_arr = gaussian_filter1d(audio["sub"], sigma=10.0).astype(np.float32)
    cam_z_prof, vel_prof, t_cross = build_master_cam_z_profile(audio)

    sfx_wav = None
    if not no_audio:
        sfx_wav = os.path.join(SCRIPT_DIR, "_live_audio_48k.wav")
        print("Synthesizing stereo glass-crack & portal foley audio...", flush=True)
        build_sfx_track(sfx_wav, music_path=music_path, audio_start=audio_start)

    print(f"Starting GPU live engine ({win_w}x{win_h}, {ssaa}x SSAA)...", flush=True)
    renderer = TikTokUltraRenderer(win_w, win_h, ss=ssaa)
    # Prime frozen shatter texture immediately so seeking anywhere in the timeline works cleanly!
    _ = renderer.render_frame_at_time(T_DROP - 0.02, audio, sub_sustain_arr, cam_z_prof, vel_prof, t_cross)

    pygame.init()
    audio_ready = False
    muted = no_audio
    if sfx_wav and os.path.exists(sfx_wav):
        try:
            pygame.mixer.init(frequency=48000, size=-16, channels=2, buffer=1024)
            pygame.mixer.music.load(sfx_wav)
            audio_ready = True
        except Exception as exc:
            print(f"Audio playback unavailable ({exc}); continuing muted.", flush=True)

    # Fit window nicely inside desktop monitor height if needed
    info = pygame.display.Info()
    disp_w, disp_h = win_w, win_h
    max_h = max(480, int(info.current_h * 0.88))
    if disp_h > max_h:
        scale_f = max_h / float(disp_h)
        disp_w, disp_h = int(disp_w * scale_f), int(disp_h * scale_f)

    fullscreen = False
    screen = pygame.display.set_mode((disp_w, disp_h), pygame.RESIZABLE)
    pygame.display.set_caption("SHATTERED ASCII EYE // LIVE GPU (@larpmde) — SPACE: Pause | ←/→: Seek | R: Restart | M: Mute | F: Fullscreen")

    def start_audio_at(t_sec: float):
        if not audio_ready or muted:
            return
        try:
            pygame.mixer.music.play(loops=-1, start=float(t_sec % DURATION))
        except Exception:
            pygame.mixer.music.play(loops=-1)

    clock = pygame.time.Clock()
    paused = False
    sim_t = 0.0
    last_wall = time.perf_counter()
    start_audio_at(0.0)
    fps_smooth = 60.0

    print("LIVE WINDOW RUNNING! Controls: SPACE=Pause | R=Restart | Left/Right=Seek 2s | M=Mute | F=Fullscreen | S=Screenshot | ESC=Quit", flush=True)

    try:
        running = True
        while running:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.VIDEORESIZE and not fullscreen:
                    disp_w, disp_h = max(180, ev.w), max(320, ev.h)
                    screen = pygame.display.set_mode((disp_w, disp_h), pygame.RESIZABLE)
                elif ev.type == pygame.KEYDOWN:
                    if ev.key in (pygame.K_ESCAPE, pygame.K_q):
                        running = False
                    elif ev.key == pygame.K_SPACE:
                        paused = not paused
                        if audio_ready and not muted:
                            if paused:
                                pygame.mixer.music.pause()
                            else:
                                pygame.mixer.music.unpause()
                        last_wall = time.perf_counter()
                    elif ev.key == pygame.K_r:
                        sim_t = 0.0
                        last_wall = time.perf_counter()
                        if audio_ready and not muted and not paused:
                            start_audio_at(0.0)
                    elif ev.key == pygame.K_LEFT:
                        sim_t = (sim_t - 2.0) % DURATION
                        last_wall = time.perf_counter()
                        if audio_ready and not muted and not paused:
                            start_audio_at(sim_t)
                    elif ev.key == pygame.K_RIGHT:
                        sim_t = (sim_t + 2.0) % DURATION
                        last_wall = time.perf_counter()
                        if audio_ready and not muted and not paused:
                            start_audio_at(sim_t)
                    elif ev.key == pygame.K_m:
                        muted = not muted
                        if audio_ready:
                            if muted:
                                pygame.mixer.music.stop()
                            elif not paused:
                                start_audio_at(sim_t)
                    elif ev.key == pygame.K_f:
                        fullscreen = not fullscreen
                        if fullscreen:
                            screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                        else:
                            screen = pygame.display.set_mode((disp_w, disp_h), pygame.RESIZABLE)
                    elif ev.key == pygame.K_s:
                        snap_p = os.path.join(SCRIPT_DIR, f"screenshot_{sim_t:05.2f}s.png")
                        pil_snap = renderer.render_frame_at_time(sim_t, audio, sub_sustain_arr, cam_z_prof, vel_prof, t_cross)
                        pil_snap.save(snap_p)
                        print(f"Saved screenshot -> {snap_p}", flush=True)

            now = time.perf_counter()
            dt = min(0.1, now - last_wall)
            last_wall = now
            if not paused:
                prev_t = sim_t
                sim_t = (sim_t + dt) % DURATION
                if sim_t < prev_t and audio_ready and not muted:
                    start_audio_at(sim_t)

            pil_im = renderer.render_frame_at_time(sim_t, audio, sub_sustain_arr, cam_z_prof, vel_prof, t_cross)
            surf = pygame.image.frombuffer(pil_im.tobytes(), (win_w, win_h), "RGB")

            sw, sh = screen.get_size()
            screen.fill((0, 0, 0))
            # Preserve exact 9:16 aspect ratio centered inside any window / fullscreen monitor
            scale = min(sw / float(win_w), sh / float(win_h))
            tw, th = max(1, int(win_w * scale)), max(1, int(win_h * scale))
            if (tw, th) != (win_w, win_h):
                surf = pygame.transform.smoothscale(surf, (tw, th))
            screen.blit(surf, ((sw - tw) // 2, (sh - th) // 2))
            pygame.display.flip()

            inst_fps = clock.get_fps()
            if inst_fps > 1.0:
                fps_smooth = fps_smooth * 0.9 + inst_fps * 0.1
            pygame.display.set_caption(
                f"SHATTERED ASCII EYE // {sim_t:04.1f}s / {DURATION:.0f}s | {fps_smooth:.0f} FPS (@larpmde)"
            )
            clock.tick(60)
    finally:
        if audio_ready:
            try:
                pygame.mixer.music.stop()
                pygame.mixer.music.unload()
            except Exception:
                pass
        pygame.quit()
        renderer.release()
        if sfx_wav and os.path.exists(sfx_wav):
            try:
                os.remove(sfx_wav)
            except OSError:
                pass


def main():
    parser = argparse.ArgumentParser(description="Shattered ASCII Eye — Real-Time GPU Engine & 2x-SSAA Renderer (@larpmde)")
    parser.add_argument("--live", action="store_true", help="Open real-time GPU live window (DEFAULT when no mode flag is given)")
    parser.add_argument("--preview", action="store_true", help="Render 4 HD keyframes + preview_strip.png (fast)")
    parser.add_argument("--render", action="store_true", help="Render full 22.0s 1080x1920 infinite-loop MP4")
    parser.add_argument("--audio", type=str, default=None, help="Optional MP3/WAV track to sync FFT & mix with glass SFX")
    parser.add_argument("--audio-start", type=float, default=0.0, help="Start offset in seconds inside --audio track")
    parser.add_argument("--fps", type=int, default=30, choices=[30, 60], help="Output MP4 FPS (30 recommended for TikTok)")
    parser.add_argument("--ssaa", type=int, default=2, choices=[1, 2], help="Supersampling for --render/--preview (default 2)")
    parser.add_argument("--live-height", type=int, default=960, help="Live window vertical resolution (default 960 -> 540x960)")
    parser.add_argument("--out", type=str, default=os.path.join(SCRIPT_DIR, "shattered_ascii_eye.mp4"), help="Output MP4 path")
    parser.add_argument("--no-audio", action="store_true", help="Run/export silent without SFX/audio")
    args = parser.parse_args()

    if args.audio:
        if not os.path.exists(args.audio):
            raise FileNotFoundError(f"Audio file not found: {args.audio}")
        print(f"Extracting FFT audio envelopes from {args.audio} (start={args.audio_start:.2f}s)...", flush=True)
        audio = extract_audio_envelopes_from_file(args.audio, args.audio_start)
    else:
        audio = build_synthetic_audio_envelopes()

    if args.render:
        render_video(
            audio,
            out_mp4=args.out,
            fps=args.fps,
            ssaa=args.ssaa,
            music_path=args.audio,
            audio_start=args.audio_start,
            no_audio=args.no_audio,
        )
    elif args.preview:
        render_preview(audio, ssaa=args.ssaa)
    else:
        lh = max(480, min(1920, args.live_height))
        lw = int(round(lh * (9.0 / 16.0)))
        run_live(
            audio,
            win_w=lw,
            win_h=lh,
            ssaa=1,
            music_path=args.audio,
            audio_start=args.audio_start,
            no_audio=args.no_audio,
        )


if __name__ == "__main__":
    main()
