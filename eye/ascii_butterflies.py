"""
ascii_butterflies.py — True 3D ASCII-Symbol Butterflies (matching user's reference screenshot!)
+ Only 3 world-anchored slow-flapping flank butterflies (fixed in 3D world space -> camera flies PAST them
  and they naturally stay behind the camera!)
+ Authentic TouchDesigner CV Tracking HUD: thin 1px red & light-grey boxes, full-width faint horizontal
  tracking scanlines, tiny cyan/white tracking dots, faint dashed connector lines, and crisp `x: ... y: ...` coords!
"""

from __future__ import annotations

import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _wing_boundary_r(theta: np.ndarray) -> np.ndarray:
    """Anatomical Swallowtail butterfly wing silhouette (right wing, x >= 0)."""
    fw = 1.42 * np.exp(-((theta - 0.56) / 0.50) ** 2) + 0.35 * np.exp(-((theta - 0.14) / 0.24) ** 2)
    hw = 0.88 * np.exp(-((theta + 0.58) / 0.44) ** 2) * (1.0 + 0.065 * np.sin(theta * 18.0))
    tail = 0.54 * np.exp(-((theta + 0.92) / 0.085) ** 2)
    return np.maximum(fw, hw + tail)


def build_ascii_butterfly_template(seed: int = 303) -> dict[str, np.ndarray]:
    """
    Build a 3D Butterfly made of CRISP STRUCTURED ASCII CODE SYMBOLS on a clean 3D wing lattice
    (EXACTLY like media_1796416689634_ae0c21a3.jpg!):
      - Bright white dense symbols (`M`, `@`, `%`, `#`, `8`, `&`) on wing highlights & bright core
      - Crisp mid-lavender/silver symbols (`+`, `*`, `=`, `/`, `?`) across mid-wing cells
      - Subtle dim violet-indigo symbols (`-`, `:`, `;`, `.`) around wing margins & fading trailing dust!
    Returns:
      pos:  (N, 3) local 3D position (+X right wing, +Y forward, +Z dorsal)
      col:  (N, 3) exact lavender-white / violet-obsidian reference palette
      meta: (N, 4) [wing_side (-1/0/+1), flex_r, glyph_idx (in GLYPH_RAMP 0..25), size_scale]
    """
    rng = np.random.default_rng(seed)
    pos_l, col_l, side_l, flex_l, glyph_l, sz_l = [], [], [], [], [], []

    # GLYPH_RAMP in render_eye_only.py:
    # " .,:;!/|\~+-=?*#%@MW&8$01@"
    #  01234567890123456789012345
    # Bright heavy:  16(%), 17(@), 18(M), 19(W), 15(#), 21(8), 20(&)
    # Mid crisp:     11(+), 14(*), 12(-), 13(=), 23(0), 24(1), 6(/)
    # Faint sparse:  1(.), 2(,), 3(:), 4(;), 12(-), 9(~)
    heavy_glyphs = np.array([16, 18, 19, 15, 16, 18, 11, 21], dtype=np.float32)  # % M W # % M + 8
    mid_glyphs   = np.array([11, 16, 14, 12, 11, 16, 13, 23], dtype=np.float32)  # + % * - + % = 0
    light_glyphs = np.array([12, 3, 1, 11, 4, 1, 12, 9], dtype=np.float32)       # - : . + ; . - ~

    # Structured 2D monospace lattice with crisp spacing so EVERY `%`, `+`, `-`, `M` symbol breathes cleanly!
    step_x = 0.070
    step_y = 0.088
    gx_vals = np.arange(0.06, 1.56, step_x, dtype=np.float32)
    gy_vals = np.arange(-1.28, 1.38, step_y, dtype=np.float32)
    GX, GY = np.meshgrid(gx_vals, gy_vals)
    GX = GX.ravel()
    GY = GY.ravel()

    R = np.sqrt(GX * GX + GY * GY)
    TH = np.arctan2(GY, GX)
    RMAX = _wing_boundary_r(TH)
    RFRAC = R / np.maximum(RMAX, 1e-4)

    # Keep lattice points inside wing + a delicate scattered halo of fading ASCII symbols just outside!
    inside = RFRAC <= 1.02
    halo_prob = np.exp(-((np.maximum(0.0, RFRAC - 1.0) / 0.24) ** 2)) * 0.26
    keep = inside | (rng.random(len(RFRAC)) < halo_prob)

    gx_k = GX[keep]
    gy_k = GY[keep]
    rf_k = RFRAC[keep]
    th_k = TH[keep]

    for sgn in (-1.0, 1.0):
        wx = sgn * gx_k
        wy = gy_k
        # Subtle organic 3D wing arch
        wz = 0.07 * np.sin(np.clip(rf_k, 0.0, 1.0) * math.pi) + 0.025 * np.sin(th_k * 3.0)

        # Brightness map across the wing (matches reference: glowing white wing-root/vein ribs + soft lavender margins!)
        vein = np.exp(-((np.abs(np.sin((th_k - 0.14 * rf_k) * 8.5))) / 0.24) ** 2)
        inner_core = np.exp(-((rf_k - 0.28) / 0.34) ** 2)
        rim_band = np.exp(-((rf_k - 0.86) / 0.14) ** 2)
        spot1 = np.exp(-(((gx_k - 0.68) ** 2 + (gy_k - 0.44) ** 2) / 0.032))
        spot2 = np.exp(-(((gx_k - 0.46) ** 2 + (gy_k + 0.36) ** 2) / 0.024))

        lum = (
            0.34
            + 0.44 * inner_core
            + 0.30 * vein
            + 0.26 * rim_band
            + 0.35 * (spot1 + spot2)
        ) * np.where(rf_k <= 1.0, 1.0, np.exp(-((rf_k - 1.0) / 0.20) ** 2) * 0.55)
        lum += rng.normal(0.0, 0.11, size=len(lum)).astype(np.float32)
        lum = np.clip(lum, 0.05, 1.25)

        # Assign ASCII character strictly by brightness tier (EXACTLY like media_1796416689634_ae0c21a3.jpg!)
        n = len(lum)
        g_hi = heavy_glyphs[rng.integers(0, len(heavy_glyphs), size=n)]
        g_md = mid_glyphs[rng.integers(0, len(mid_glyphs), size=n)]
        g_lo = light_glyphs[rng.integers(0, len(light_glyphs), size=n)]
        glyph = np.where(lum > 0.72, g_hi, np.where(lum > 0.36, g_md, g_lo))

        # Exact reference color palette: blinding clean white highlights -> cool lavender -> muted dusky violet
        c_lo = np.array([0.38, 0.24, 0.62], dtype=np.float32)
        c_md = np.array([0.78, 0.66, 0.96], dtype=np.float32)
        c_hi = np.array([1.22, 1.18, 1.32], dtype=np.float32)

        t1 = np.clip((lum - 0.12) / 0.48, 0.0, 1.0)[:, None]
        t2 = np.clip((lum - 0.62) / 0.45, 0.0, 1.0)[:, None]
        col = c_lo * (1.0 - t1) + c_md * t1
        col = col * (1.0 - t2) + c_hi * t2
        # Occasional faint crimson-violet accent (~5%) tying subtly to the Eye's bloody tear!
        is_acc = (rng.random(n) < 0.05) & (lum > 0.45)
        col = np.where(is_acc[:, None], np.array([1.05, 0.32, 0.58], dtype=np.float32), col)

        # Drop very faint holes organically so wing reads as airy floating ASCII typography
        visible = lum > 0.14
        pos_l.append(np.stack([wx[visible], wy[visible], wz[visible]], axis=-1).astype(np.float32))
        col_l.append(col[visible].astype(np.float32))
        side_l.append(np.full(int(np.sum(visible)), sgn, dtype=np.float32))
        flex_l.append(np.clip(gx_k[visible] / 1.48, 0.0, 1.0).astype(np.float32))
        glyph_l.append(glyph[visible].astype(np.float32))
        sz_l.append((0.88 + 0.36 * np.clip(lum[visible], 0.0, 1.0)).astype(np.float32))

    # Thorax & antennae from crisp vertical monospace characters (`|`, `:`, `+`, `M`, `0`)
    ty = np.arange(-0.52, 0.42, 0.065, dtype=np.float32)
    b_pos = np.stack([np.zeros_like(ty), ty, np.zeros_like(ty)], axis=-1).astype(np.float32)
    b_col = np.broadcast_to(np.array([1.18, 1.14, 1.28], dtype=np.float32)[None, :], (len(ty), 3)).copy()
    pos_l.append(b_pos)
    col_l.append(b_col)
    side_l.append(np.zeros(len(ty), dtype=np.float32))
    flex_l.append(np.zeros(len(ty), dtype=np.float32))
    glyph_l.append(rng.choice(np.array([18, 16, 11, 7], dtype=np.float32), size=len(ty)))
    sz_l.append(np.full(len(ty), 1.15, dtype=np.float32))

    for sgn in (-1.0, 1.0):
        au = np.linspace(0.08, 1.0, 8, dtype=np.float32)
        ax = sgn * (0.03 + 0.24 * (au ** 1.35))
        ay = 0.36 + 0.44 * au
        az = 0.04 + 0.14 * np.sin(au * math.pi * 0.85)
        pos_l.append(np.stack([ax, ay, az], axis=-1).astype(np.float32))
        col_l.append(np.broadcast_to(np.array([0.85, 0.78, 1.05], dtype=np.float32)[None, :], (len(au), 3)).copy())
        side_l.append(np.zeros(len(au), dtype=np.float32))
        flex_l.append(au * 0.25)
        glyph_l.append(rng.choice(np.array([12, 11, 3, 1], dtype=np.float32), size=len(au)))
        sz_l.append(np.full(len(au), 0.90, dtype=np.float32))

    pos_all = np.concatenate(pos_l, axis=0).astype(np.float32)
    col_all = np.concatenate(col_l, axis=0).astype(np.float32)
    meta_all = np.stack(
        [
            np.concatenate(side_l, axis=0),
            np.concatenate(flex_l, axis=0),
            np.concatenate(glyph_l, axis=0),
            np.concatenate(sz_l, axis=0),
        ],
        axis=-1,
    ).astype(np.float32)
    return {"pos": pos_all, "col": col_all, "meta": meta_all}


def eval_world_anchored_butterflies(t: float, cam_pos: np.ndarray, t_cross: float = 10.78) -> list[dict]:
    """
    ONLY 3 ASCII-Symbol Butterflies FIXED IN TRUE 3D WORLD SPACE along the canyon flanks!
    They DO NOT follow the camera — as the camera flies forward from Z=0 to Z=-86,
    each butterfly emerges from afar on the left or right side, flaps slowly (0.52-0.62 Hz),
    sweeps naturally past the camera's side, and STAYS BEHIND THE CAMERA!
    """
    if t < t_cross - 0.15:
        return []

    cam_z = float(cam_pos[2])

    # Fixed 3D world-space coordinates in the Gothic canyon!
    # Floating in the DARK OBSIDIAN SKY right above the left/right spire peaks -> 100% crisp ASCII contrast!
    specs = [
        # Butterfly #1 (Upper-left flank against dark sky, Z = -24.5): glides past & stays behind camera at ~13.9s!
        (-1.62, 1.48, -24.5, 0.94, 0.56, 0.4, 0.22,  0.50, -0.18, "BF_01"),
        # Butterfly #2 (Upper-right flank against dark sky, Z = -46.5): glides past & stays behind camera at ~16.5s!
        ( 1.65, 1.58, -46.5, 0.96, 0.52, 2.2, 0.18, -0.52,  0.20, "BF_02"),
        # Butterfly #3 (Upper-left flank against dark sky, Z = -65.0): glides past & stays behind camera at ~18.6s!
        (-1.58, 1.62, -65.0, 0.92, 0.60, 4.1, 0.20,  0.48, -0.16, "BF_03"),
    ]

    active = []
    for wx, wy, wz, sc, hz, ph0, pit, yaw_b, rol, tag in specs:
        # Relative Z ahead of camera (negative = in front of camera, positive = ALREADY PASSED BEHIND CAMERA!)
        dz = wz - cam_z
        if dz > 0.4 or dz < -26.0:
            # Already behind the camera or too far ahead -> skip!
            continue

        # Slow hypnotic wingbeat (1.6 - 1.9 seconds per flap!)
        flap_phase = t * hz * 2.0 * math.pi + ph0
        s_wave = math.sin(flap_phase)
        flap_ang = 0.22 + 0.68 * (s_wave + 0.16 * math.sin(2.0 * flap_phase))

        # Tiny gentle organic hovering bob in world space (still anchored at wz so camera flies right past it!)
        world_pos = np.array(
            [
                wx + 0.28 * math.sin(t * 0.45 + ph0),
                wy + 0.22 * math.sin(t * 0.60 + ph0) - 0.12 * math.cos(flap_phase),
                wz,
            ],
            dtype=np.float32,
        )

        # Fade cleanly in from far distance (-26..-18) and softly out right as it passes behind the lens (-1.4..+0.3)
        dist_ahead = -dz
        vis = min(1.0, max(0.0, (25.0 - dist_ahead) / 7.0)) * min(1.0, max(0.0, (dist_ahead - 0.35) / 1.35))
        if vis <= 0.02:
            continue

        cy, sy = math.cos(yaw_b + 0.14 * math.sin(t * 0.4 + ph0)), math.sin(yaw_b + 0.14 * math.sin(t * 0.4 + ph0))
        cp, sp = math.cos(pit), math.sin(pit)
        cr, sr = math.cos(rol), math.sin(rol)
        ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=np.float32)
        rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]], dtype=np.float32)
        rz = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]], dtype=np.float32)
        rot = ry @ rx @ rz

        active.append(
            {
                "pos": world_pos,
                "rot": rot,
                "scale": sc,
                "flap": flap_ang,
                "flap_phase": flap_phase,
                "vis": vis,
                "dist": dist_ahead,
                "tag": tag,
            }
        )
    return active


# ---------------------------------------------------------------------------
# AUTHENTIC REFERENCE CV TRACKING HUD (media_1796416689634_ae0c21a3.jpg style!)
# Thin 1px crimson & light-grey boxes + full-width faint horizontal tracking scanlines
# + tiny cyan/white tracking dots + faint dashed diagonal line + crisp `x: ... y: ...` labels!
# ---------------------------------------------------------------------------
_HUD_FONT_CACHE: dict[int, ImageFont.FreeTypeFont] = {}


def _get_hud_font(size: int = 18) -> ImageFont.FreeTypeFont:
    size = max(10, int(size))
    if size not in _HUD_FONT_CACHE:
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
        _HUD_FONT_CACHE[size] = fnt if fnt is not None else ImageFont.load_default()
    return _HUD_FONT_CACHE[size]


def _project_point(wpos: np.ndarray, vp_row_major: np.ndarray, w: int, h: int) -> tuple[float, float, float] | None:
    v4 = np.array([wpos[0], wpos[1], wpos[2], 1.0], dtype=np.float32)
    clip = vp_row_major @ v4
    if clip[3] <= 0.45:
        return None
    ndc_x = float(clip[0] / clip[3])
    ndc_y = float(clip[1] / clip[3])
    if abs(ndc_x) > 1.10 or abs(ndc_y) > 1.10:
        return None
    sx = (ndc_x * 0.5 + 0.5) * w
    sy = (0.5 - ndc_y * 0.5) * h
    return sx, sy, float(clip[3])


def _draw_dashed_line(draw: ImageDraw.ImageDraw, p0: tuple[float, float], p1: tuple[float, float], color: tuple[int, int, int, int]):
    n = 28
    for i in range(0, n, 2):
        u0 = i / float(n)
        u1 = min(1.0, (i + 1) / float(n))
        a = (p0[0] + (p1[0] - p0[0]) * u0, p0[1] + (p1[1] - p0[1]) * u0)
        b = (p0[0] + (p1[0] - p0[0]) * u1, p0[1] + (p1[1] - p0[1]) * u1)
        draw.line([a, b], fill=color, width=1)


def _rects_overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int], pad: int = 6) -> bool:
    return not (a[2] + pad < b[0] or a[0] - pad > b[2] or a[3] + pad < b[1] or a[1] - pad > b[3])


def composite_ascii_butterfly_hud(
    frame_rgb_pil: Image.Image,
    butterflies: list[dict],
    vp_row_major: np.ndarray,
    fade_mult: float = 1.0,
) -> Image.Image:
    if not butterflies or fade_mult <= 0.02:
        return frame_rgb_pil

    w, h = frame_rgb_pil.size
    ui_s = w / 1080.0
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = _get_hud_font(int(round(18 * ui_s)))
    placed_labels: list[tuple[int, int, int, int]] = []

    for bf in butterflies:
        vis = float(bf["vis"]) * float(fade_mult)
        dist = float(bf["dist"])
        # Show HUD crisply when butterfly is in midground (2.5m .. 19m ahead)
        hud_vis = vis * min(1.0, max(0.0, (19.5 - dist) / 5.5)) * min(1.0, max(0.0, (dist - 1.5) / 2.0))
        if hud_vis < 0.08:
            continue

        pos = bf["pos"]
        rot = bf["rot"]
        sc = float(bf["scale"])
        flap = float(bf["flap"])
        cf, sf = math.cos(flap), math.sin(flap)

        def wing_world(lx: float, ly: float, lz: float) -> np.ndarray:
            sgn = 1.0 if lx >= 0 else -1.0
            rx = abs(lx) * cf
            rz = lz + abs(lx) * sf
            local = np.array([sgn * rx, ly, rz], dtype=np.float32) * sc
            return pos + (rot @ local)

        # Match media_1796416689634_ae0c21a3.jpg:
        # 1 big crimson box over upper/right wing, 1 crisp grey/white box over left wing,
        # 1 small crimson core box, plus faint horizontal scanlines through key nodes!
        node_specs = [
            (wing_world( 0.62,  0.48, 0.04), 108, 145, "red",  True,  True),
            (wing_world(-0.68,  0.10, 0.04), 125,  88, "grey", True,  False),
            (wing_world( 0.08,  0.05, 0.03),  34,  38, "red",  False, False),
            (wing_world( 0.82, -0.58, 0.02),  12,  12, "dot",  True,  False),
        ]

        projected = []
        for wp, bw_ref, bh_ref, style, show_lbl, scanline in node_specs:
            pr = _project_point(wp, vp_row_major, w, h)
            if pr is None:
                continue
            sx, sy, depth = pr
            d_scale = min(1.35, max(0.30, 7.2 / max(depth, 2.0))) * ui_s
            projected.append((sx, sy, bw_ref * d_scale, bh_ref * d_scale, style, show_lbl, scanline))

        if len(projected) < 2:
            continue

        alpha = max(0, min(235, int(hud_vis * 230)))
        red_col = (232, 36, 68, alpha)
        grey_col = (205, 200, 224, int(alpha * 0.78))
        scan_col = (195, 188, 225, int(alpha * 0.32))
        dash_col = (225, 220, 245, int(alpha * 0.52))
        txt_col = (242, 238, 255, alpha)
        sh_col = (6, 3, 14, int(alpha * 0.88))
        dot_col = (155, 245, 235, alpha)

        # Subtle dashed diagonal connector linking left & right tracked wing nodes (exact ref detail!)
        _draw_dashed_line(draw, (projected[0][0], projected[0][1]), (projected[1][0], projected[1][1]), dash_col)

        for sx, sy, bw, bh, style, show_lbl, scanline in projected:
            x0, y0 = int(sx - bw), int(sy - bh)
            x1, y1 = int(sx + bw), int(sy + bh)

            # Faint full-width horizontal tracking scanline (signature look of media_1796416689634_ae0c21a3.jpg!)
            if scanline and 40 < y0 < h - 40:
                draw.line([(0, y0), (w, y0)], fill=scan_col, width=1)
                draw.line([(0, int(sy)), (w, int(sy))], fill=scan_col, width=1)

            if style == "red":
                draw.rectangle([x0, y0, x1, y1], outline=red_col, width=1)
            elif style == "grey":
                draw.rectangle([x0, y0, x1, y1], outline=grey_col, width=1)

            draw.ellipse([sx - 2.5, sy - 2.5, sx + 2.5, sy + 2.5], fill=dot_col)

            if show_lbl and 14 < sx < w - 14 and 28 < sy < h - 28:
                lbl = f"x: {int(sx)}  y: {int(sy)}"
                tb = draw.textbbox((0, 0), lbl, font=font)
                lw, lh = tb[2] - tb[0], tb[3] - tb[1]
                # Place label neatly at top-right of red box or top-left of grey box (exact ref placement!)
                pref_x = (x1 - lw) if style == "red" else (x0 + 2)
                candidates = [
                    (max(10, min(w - lw - 10, pref_x)), max(10, y0 - lh - 6)),
                    (max(10, min(w - lw - 10, int(sx) + 8)), max(10, int(sy) - lh // 2)),
                    (max(10, min(w - lw - 10, x0 + 2)), min(h - lh - 10, y1 + 6)),
                ]
                for cx, cy in candidates:
                    rect = (cx, cy, cx + lw, cy + lh)
                    if not any(_rects_overlap(rect, prev, pad=8) for prev in placed_labels):
                        placed_labels.append(rect)
                        draw.text((cx + 1, cy + 1), lbl, fill=sh_col, font=font)
                        draw.text((cx, cy), lbl, fill=txt_col, font=font)
                        break

    return Image.alpha_composite(frame_rgb_pil.convert("RGBA"), overlay).convert("RGB")
