"""
eye_core.py — Core Geometry, Camera Choreography & GLSL Shaders for Shattered ASCII Eye (Ultra 2x-SSAA)
Author: @larpmde (https://t.me/larpmde)
"""


from __future__ import annotations

import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter1d

from world_gen import FLOOR_Y, LOOP_Z



VID_W, VID_H = 1080, 1920
FPS = 60
DURATION = 22.00
N_FRAMES = int(round(DURATION * FPS))

# Exact timeline cue points (seconds)
T_CUTOFF = 6.0
T_CLOSED = 6.85
T_OPEN_START = 7.82
T_OPEN_FULL = 8.46
T_CRACK_1 = 8.54
T_SILENCE = 8.68
T_CRACK_3 = 8.85
T_DROP = 9.02

GLYPH_RAMP = ' .,:;!/|\\~+-=?*#%@MW&8$01@'
GLITCH_CHARS = 'VOIDNULERK!?X@#0'


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else (hi if x > hi else x)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = clamp((x - e0) / (e1 - e0 + 1e-9))
    return t * t * (3.0 - 2.0 * t)


def smootherstep(e0: float, e1: float, x: float) -> float:
    t = clamp((x - e0) / (e1 - e0 + 1e-9))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def perspective_mat(fov_deg: float, aspect: float, near: float, far: float) -> np.ndarray:
    f = 1.0 / math.tan(math.radians(fov_deg) * 0.5)
    m = np.zeros((4, 4), dtype=np.float32)
    m[0, 0] = f / aspect
    m[1, 1] = f
    m[2, 2] = (far + near) / (near - far)
    m[2, 3] = (2.0 * far * near) / (near - far)
    m[3, 2] = -1.0
    return m


def look_at_mat(eye: np.ndarray, target: np.ndarray, up: np.ndarray) -> np.ndarray:
    f = target - eye
    f = f / (np.linalg.norm(f) + 1e-9)
    s = np.cross(f, up)
    s = s / (np.linalg.norm(s) + 1e-9)
    u = np.cross(s, f)
    m = np.eye(4, dtype=np.float32)
    m[0, :3] = s
    m[1, :3] = u
    m[2, :3] = -f
    m[0, 3] = -float(np.dot(s, eye))
    m[1, 3] = -float(np.dot(u, eye))
    m[2, 3] = float(np.dot(f, eye))
    return m


def build_glyph_atlas(cell_w: int = 18, cell_h: int = 27) -> np.ndarray:
    """High-contrast 2-row Consolas Bold atlas (matches crimson_eye's crisp tiny ink glyphs!)."""
    cols = 32
    img = Image.new("L", (cols * cell_w, 2 * cell_h), 0)
    draw = ImageDraw.Draw(img)

    font = None
    for fp in (
        r"C:\Windows\Fonts\consolab.ttf",
        r"C:\Windows\Fonts\courbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/System/Library/Fonts/Menlo.ttc",
    ):
        if os.path.exists(fp):
            font = ImageFont.truetype(fp, int(cell_h * 0.88))
            break
    if font is None:
        font = ImageFont.load_default()

    for row_idx, charset in enumerate([GLYPH_RAMP, GLITCH_CHARS]):
        for col_idx, ch in enumerate(charset):
            x0 = col_idx * cell_w
            y0 = row_idx * cell_h
            if ch == "█":
                draw.rectangle([x0 + 1, y0 + 2, x0 + cell_w - 2, y0 + cell_h - 2], fill=255)
            else:
                bbox = draw.textbbox((0, 0), ch, font=font)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
                tx = x0 + (cell_w - tw) * 0.5 - bbox[0]
                ty = y0 + (cell_h - th) * 0.5 - bbox[1]
                draw.text((tx, ty), ch, fill=255, font=font)

    arr = np.clip(np.asarray(img, dtype=np.float32) * 1.25, 0, 255).astype(np.uint8)
    return np.flipud(arr).copy()


def build_3d_shards(plane_w: float, plane_h: float, seed: int = 1337) -> tuple[np.ndarray, int]:
    """56 razor-sharp 3D glass shards cut from the wide eye's iris & pupil cavity, textured with frozen ASCII."""
    rng = np.random.default_rng(seed)
    verts = []
    aspect = plane_h / plane_w  # 1.7778

    n_inner = 22
    n_mid = 20
    n_outer = 14

    def eye_to_world(ex: float, ey: float) -> tuple[float, float, float, float]:
        # ex in [-0.5, 0.5], ey in [-0.5*aspect, 0.5*aspect]
        u = 0.5 + ex
        v = 0.5 + ey / aspect
        wx = ex * plane_w
        wy = (ey / aspect) * plane_h
        return wx, wy, u, v

    def add_shard_poly(pts_2d: list[tuple[float, float]], tier: int, sidx: int, total: int):
        wpts = [eye_to_world(x, y) for (x, y) in pts_2d]
        cx = float(np.mean([p[0] for p in wpts]))
        cy = float(np.mean([p[1] for p in wpts]))
        cu = float(np.mean([p[2] for p in wpts]))
        cv = float(np.mean([p[3] for p in wpts]))

        rad_dir = np.array([cx, cy], dtype=np.float32)
        rad_dir /= float(np.linalg.norm(rad_dir)) + 1e-5

        if tier == 0:
            vz = rng.uniform(2.0, 3.6)
            vr = rng.uniform(0.60, 1.55)
            delay = rng.uniform(0.0, 0.04)
        elif tier == 1:
            vz = rng.uniform(1.3, 2.7)
            vr = rng.uniform(0.85, 1.95)
            delay = rng.uniform(0.02, 0.08)
        else:
            vz = rng.uniform(1.7, 3.3)
            vr = rng.uniform(1.10, 2.30)
            delay = rng.uniform(0.0, 0.11)

        vx = float(rad_dir[0] * vr + rng.normal(0.0, 0.22))
        vy = float(rad_dir[1] * vr + rng.normal(0.0, 0.22))
        rot_ax = rng.normal(0.0, 1.0, size=3).astype(np.float32)
        rot_ax /= np.linalg.norm(rot_ax) + 1e-6
        rot_spd = float(rng.uniform(1.8, 5.0))
        sid = sidx / float(total)
        thick = 0.016 if tier < 2 else 0.010
        n_v = len(wpts)

        def emit_tri(p0, p1, p2, uv0, uv1, uv2, e0, e1, e2, nrm):
            for p, uv, em in [(p0, uv0, e0), (p1, uv1, e1), (p2, uv2, e2)]:
                verts.append(
                    [
                        p[0], p[1], p[2],
                        nrm[0], nrm[1], nrm[2],
                        uv[0], uv[1],
                        cx, cy, 0.0,
                        vx, vy, vz,
                        rot_ax[0], rot_ax[1], rot_ax[2],
                        rot_spd, delay, em, sid,
                    ]
                )

        for i in range(n_v):
            a = wpts[i]
            b = wpts[(i + 1) % n_v]
            p_c = (0.0, 0.0, thick * 0.5)
            p_a = (a[0] - cx, a[1] - cy, thick * 0.5)
            p_b = (b[0] - cx, b[1] - cy, thick * 0.5)
            emit_tri(p_c, p_a, p_b, (cu, cv), (a[2], a[3]), (b[2], b[3]), 0.0, 1.0, 1.0, (0.0, 0.0, 1.0))
            p_cb = (0.0, 0.0, -thick * 0.5)
            p_ab = (a[0] - cx, a[1] - cy, -thick * 0.5)
            p_bb = (b[0] - cx, b[1] - cy, -thick * 0.5)
            emit_tri(p_cb, p_bb, p_ab, (cu, cv), (b[2], b[3]), (a[2], a[3]), 0.0, 1.0, 1.0, (0.0, 0.0, -1.0))
            ex_v = np.array([b[0] - a[0], b[1] - a[1], 0.0], dtype=np.float32)
            sn = np.array([ex_v[1], -ex_v[0], 0.0], dtype=np.float32)
            sn /= np.linalg.norm(sn) + 1e-6
            emit_tri(p_a, p_ab, p_b, (a[2], a[3]), (a[2], a[3]), (b[2], b[3]), 1.0, 1.0, 1.0, tuple(sn))
            emit_tri(p_b, p_ab, p_bb, (b[2], b[3]), (a[2], a[3]), (b[2], b[3]), 1.0, 1.0, 1.0, tuple(sn))

    total = n_inner + n_mid + n_outer
    idx = 0
    angles0 = np.linspace(0.0, 2.0 * math.pi, n_inner, endpoint=False) + rng.uniform(-0.07, 0.07, size=n_inner)
    for i in range(n_inner):
        a0 = float(angles0[i])
        a1 = float(angles0[(i + 1) % n_inner])
        if a1 < a0:
            a1 += 2.0 * math.pi
        r_in = float(rng.uniform(0.015, 0.055))
        r_out0 = float(rng.uniform(0.115, 0.175))
        r_out1 = float(rng.uniform(0.115, 0.175))
        am = 0.5 * (a0 + a1) + float(rng.uniform(-0.05, 0.05))
        add_shard_poly([(r_in * math.cos(am), r_in * math.sin(am)), (r_out0 * math.cos(a0), r_out0 * math.sin(a0)), (r_out1 * math.cos(a1), r_out1 * math.sin(a1))], 0, idx, total)
        idx += 1

    angles1 = np.linspace(0.0, 2.0 * math.pi, n_mid, endpoint=False) + rng.uniform(-0.06, 0.06, size=n_mid)
    for i in range(n_mid):
        a0 = float(angles1[i])
        a1 = float(angles1[(i + 1) % n_mid])
        if a1 < a0:
            a1 += 2.0 * math.pi
        r0 = float(rng.uniform(0.135, 0.175))
        r1 = float(rng.uniform(0.22, 0.30))
        add_shard_poly(
            [
                (r0 * math.cos(a0), r0 * math.sin(a0)),
                (r1 * math.cos(a0 + 0.02), r1 * math.sin(a0 + 0.02)),
                (r1 * 0.94 * math.cos(a1 - 0.02), r1 * 0.94 * math.sin(a1 - 0.02)),
                (r0 * math.cos(a1), r0 * math.sin(a1)),
            ],
            1, idx, total,
        )
        idx += 1

    for i in range(n_outer):
        a = float(rng.uniform(0.0, 2.0 * math.pi))
        r = float(rng.uniform(0.08, 0.27))
        cx0, cy0 = r * math.cos(a), r * math.sin(a)
        length = float(rng.uniform(0.06, 0.14))
        wid = float(rng.uniform(0.012, 0.030))
        da = a + float(rng.uniform(-0.35, 0.35))
        dx, dy = math.cos(da), math.sin(da)
        px, py = -dy, dx
        add_shard_poly([(cx0 + dx * length * 0.65, cy0 + dy * length * 0.65), (cx0 - dx * length * 0.35 + px * wid, cy0 - dy * length * 0.35 + py * wid), (cx0 - dx * length * 0.35 - px * wid, cy0 - dy * length * 0.35 - py * wid)], 2, idx, total)
        idx += 1

    return np.asarray(verts, dtype=np.float32), len(verts)


def build_burst_particles(plane_w: float, plane_h: float, seed: int = 2026) -> np.ndarray:
    """8,000 crystalline micro-splinters + 4,500 glowing crimson bloody-tear droplets."""
    rng = np.random.default_rng(seed)
    n_splint = 8_000
    n_tear = 4_500
    aspect = plane_h / plane_w

    ang = rng.uniform(0.0, 2.0 * math.pi, size=n_splint).astype(np.float32)
    rad = (rng.uniform(0.0, 1.0, size=n_splint) ** 0.72 * 0.26).astype(np.float32)
    ox = rad * np.cos(ang) * plane_w
    oy = (rad * np.sin(ang) / aspect) * plane_h
    oz = rng.uniform(-0.02, 0.04, size=n_splint).astype(np.float32)
    s_orig = np.stack([ox, oy, oz], axis=-1)

    spd_z = rng.uniform(0.9, 4.2, size=n_splint).astype(np.float32)
    spd_r = rng.uniform(0.35, 2.3, size=n_splint).astype(np.float32)
    s_vel = np.stack([np.cos(ang) * spd_r + rng.normal(0.0, 0.25, size=n_splint), np.sin(ang) * spd_r + rng.normal(0.0, 0.25, size=n_splint), spd_z], axis=-1).astype(np.float32)
    is_red = rng.random(n_splint) < 0.35
    s_col = np.where(
        is_red[:, None],
        np.array([1.0, 0.10, 0.18], dtype=np.float32) * rng.uniform(0.75, 1.3, size=(n_splint, 1)).astype(np.float32),
        np.array([0.92, 0.88, 1.0], dtype=np.float32) * rng.uniform(0.70, 1.25, size=(n_splint, 1)).astype(np.float32),
    )
    s_meta = np.stack([np.zeros(n_splint, dtype=np.float32), rng.uniform(0.0, 0.18, size=n_splint).astype(np.float32), rng.uniform(1.0, 3.4, size=n_splint).astype(np.float32), rng.uniform(0.0, 1.0, size=n_splint).astype(np.float32)], axis=-1)

    # Crimson bloody tear droplets originating right from the lower cracked lid margin!
    stream_id = rng.choice([0, 1], size=n_tear, p=[0.74, 0.26])
    base_x = np.where(stream_id == 0, -0.045, 0.068)
    tx = (base_x + rng.normal(0.0, 0.015, size=n_tear)) * plane_w
    ty = (rng.uniform(-0.22, -0.15, size=n_tear) / aspect) * plane_h
    tz = rng.uniform(0.02, 0.10, size=n_tear).astype(np.float32)
    t_orig = np.stack([tx, ty, tz], axis=-1).astype(np.float32)
    t_vel = np.stack([rng.normal(0.0, 0.06, size=n_tear), rng.uniform(-0.32, -0.04, size=n_tear), rng.uniform(0.04, 0.32, size=n_tear)], axis=-1).astype(np.float32)
    t_col = np.where(
        (rng.random(n_tear) < 0.15)[:, None],
        np.array([1.0, 0.55, 0.58], dtype=np.float32),
        np.array([0.96, 0.03, 0.10], dtype=np.float32) * rng.uniform(0.50, 1.30, size=(n_tear, 1)).astype(np.float32),
    ).astype(np.float32)
    t_meta = np.stack([np.ones(n_tear, dtype=np.float32), rng.uniform(0.0, 2.6, size=n_tear).astype(np.float32), rng.uniform(1.5, 3.8, size=n_tear).astype(np.float32), rng.uniform(0.0, 1.0, size=n_tear).astype(np.float32)], axis=-1)

    return np.concatenate([np.concatenate([s_orig, s_vel, s_col, s_meta], axis=-1), np.concatenate([t_orig, t_vel, t_col, t_meta], axis=-1)], axis=0).astype(np.float32)


def build_curved_eye_dome(plane_w: float, plane_h: float, nx: int = 32, ny: int = 48) -> tuple[np.ndarray, np.ndarray]:
    """
    Build a smooth 32x48 tessellated 3D spherical-bowl dome around Z=0 so the ASCII Eye
    has authentic 3D eyeball depth & curvature as the camera accelerates closer and tilts!
    Center sits right at Z=0.0; outer forehead/cheeks curve subtly back by -0.34m!
    """
    xs = np.linspace(-0.5, 0.5, nx + 1, dtype=np.float32)
    ys = np.linspace(-0.5, 0.5, ny + 1, dtype=np.float32)
    verts = []
    for j, yv in enumerate(ys):
        v = j / float(ny)
        for i, xv in enumerate(xs):
            u = i / float(nx)
            wx = xv * plane_w
            wy = yv * plane_h
            # Gentle spherical eyeball bulge toward viewer at center, curving away at cheeks/forehead!
            r2 = (xv * 1.35) ** 2 + (yv * 1.15) ** 2
            wz = -0.36 * r2
            verts.extend([wx, wy, wz, u, v])

    indices = []
    stride = nx + 1
    for j in range(ny):
        for i in range(nx):
            a = j * stride + i
            b = a + 1
            c = (j + 1) * stride + i
            d = c + 1
            indices.extend([a, b, c, b, d, c])

    return np.array(verts, dtype=np.float32), np.array(indices, dtype=np.uint32)


def build_portal_bridge_rain(n_streams: int = 240, glyphs_per_stream: int = 12, seed: int = 777) -> np.ndarray:
    """
    2,880 3D Consolas glyphs specifically stationed right across the Z = -4.5 .. +1.6
    portal threshold! Once the eye shatters at 9.02s, code glyphs physically rain THROUGH
    and slightly IN FRONT OF the broken pupil cavity — fusing the 2D ASCII Eye and 3D World!
    """
    rng = np.random.default_rng(seed)
    ang = rng.uniform(0.0, 2.0 * math.pi, size=n_streams).astype(np.float32)
    rad = rng.uniform(0.12, 1.35, size=n_streams).astype(np.float32)
    sx = rad * np.cos(ang) * 0.95
    sy_top = rng.uniform(-1.2, 2.4, size=n_streams).astype(np.float32)
    sz = rng.uniform(-4.8, 1.45, size=n_streams).astype(np.float32)
    s_spd = rng.uniform(1.4, 3.2, size=n_streams).astype(np.float32)
    s_ph = rng.uniform(0.0, 1.0, size=n_streams).astype(np.float32)
    s_step = rng.uniform(0.14, 0.22, size=n_streams).astype(np.float32)
    is_crim = rng.random(n_streams) < 0.28

    k_idx = np.arange(glyphs_per_stream, dtype=np.float32)[None, :]
    frac = k_idx / float(glyphs_per_stream - 1)
    head_mask = (k_idx < 1.5).astype(np.float32)
    trail_fade = (1.0 - frac) ** 1.35

    px = np.broadcast_to(sx[:, None], (n_streams, glyphs_per_stream))
    py = sy_top[:, None] + k_idx * s_step[:, None]
    pz = np.broadcast_to(sz[:, None], (n_streams, glyphs_per_stream))

    c_v = (
        np.array([0.76, 0.54, 1.15], dtype=np.float32) * (1.0 - frac[..., None])
        + np.array([0.24, 0.10, 0.52], dtype=np.float32) * frac[..., None]
    ) * trail_fade[..., None]
    c_v = c_v * (1.0 - head_mask[..., None]) + np.array([1.28, 1.24, 1.48], dtype=np.float32) * head_mask[..., None]

    c_r = (
        np.array([1.22, 0.12, 0.30], dtype=np.float32) * (1.0 - frac[..., None])
        + np.array([0.42, 0.02, 0.10], dtype=np.float32) * frac[..., None]
    ) * trail_fade[..., None]
    c_r = c_r * (1.0 - head_mask[..., None]) + np.array([1.45, 0.58, 0.72], dtype=np.float32) * head_mask[..., None]

    col = np.where(is_crim[:, None, None], c_r, c_v)
    g_idx = rng.integers(7, 26, size=(n_streams, glyphs_per_stream)).astype(np.float32)
    spd = np.broadcast_to(s_spd[:, None], (n_streams, glyphs_per_stream))
    ph = np.broadcast_to(s_ph[:, None], (n_streams, glyphs_per_stream))
    sz_sc = rng.uniform(0.70, 1.12, size=(n_streams, glyphs_per_stream)).astype(np.float32)

    return np.stack(
        [
            px.ravel(), py.ravel(), pz.ravel(),
            col[..., 0].ravel(), col[..., 1].ravel(), col[..., 2].ravel(),
            g_idx.ravel(), spd.ravel(), ph.ravel(), sz_sc.ravel(),
        ],
        axis=-1,
    ).astype(np.float32)


def build_code_rain_streams(n_streams: int = 1_500, glyphs_per_stream: int = 22, seed: int = 404) -> np.ndarray:
    """
    Build 33,000 unmistakable true 3D falling Consolas Bold code symbols arranged in 1,500 crisp vertical
    Matrix-style streams pouring down through the infinite LOOP_Z canyon AND visible right inside the broken pupil!
    Per glyph (10 floats):
      pos (3): base XYZ
      col (3): unified eye palette (blinding ice-white head -> amethyst-lavender trail, 24% crimson blood-code!)
      meta (4): [glyph_idx (7..25), fall_speed, stream_phase, size_scale]
    """
    rng = np.random.default_rng(seed)

    # 55% concentrated in the foreground/midground flight corridor (so code glyphs are BIG & crystal-clear!),
    # 45% weaving wider among the Gothic point-cloud cathedrals!
    n_near = int(n_streams * 0.55)
    n_wide = n_streams - n_near
    sx_near = rng.choice([-1.0, 1.0], size=n_near).astype(np.float32) * rng.uniform(0.35, 5.4, size=n_near).astype(np.float32)
    sx_wide = rng.choice([-1.0, 1.0], size=n_wide).astype(np.float32) * rng.uniform(5.0, 11.8, size=n_wide).astype(np.float32)
    sx = np.concatenate([sx_near, sx_wide], axis=0)
    rng.shuffle(sx)

    sz = rng.uniform(0.0, LOOP_Z, size=n_streams).astype(np.float32)
    s_top = rng.uniform(FLOOR_Y + 1.5, 8.2, size=n_streams).astype(np.float32)
    s_spd = rng.uniform(2.0, 4.6, size=n_streams).astype(np.float32)
    s_ph = rng.uniform(0.0, 1.0, size=n_streams).astype(np.float32)
    s_step = rng.uniform(0.24, 0.36, size=n_streams).astype(np.float32)
    is_crimson = rng.random(n_streams) < 0.24

    k_idx = np.arange(glyphs_per_stream, dtype=np.float32)[None, :]  # 0 = bright leading head, 21 = faint top tail
    frac = k_idx / float(glyphs_per_stream - 1)  # 0 at head, 1 at tail

    px = np.broadcast_to(sx[:, None], (n_streams, glyphs_per_stream))
    py = s_top[:, None] + k_idx * s_step[:, None]
    pz = np.broadcast_to(sz[:, None], (n_streams, glyphs_per_stream))

    # Color gradient along each falling code stream (strictly matching Eye palette!)
    head_mask = (k_idx < 1.5).astype(np.float32)
    trail_fade = (1.0 - frac) ** 1.28

    c_head_v = np.array([1.45, 1.40, 1.65], dtype=np.float32)
    c_mid_v  = np.array([0.78, 0.52, 1.18], dtype=np.float32)
    c_tail_v = np.array([0.26, 0.12, 0.58], dtype=np.float32)

    c_head_r = np.array([1.60, 0.62, 0.78], dtype=np.float32)
    c_mid_r  = np.array([1.28, 0.12, 0.30], dtype=np.float32)
    c_tail_r = np.array([0.46, 0.03, 0.12], dtype=np.float32)

    t_col = frac[..., None]
    v_col = (c_mid_v * (1.0 - t_col) + c_tail_v * t_col) * trail_fade[..., None]
    v_col = v_col * (1.0 - head_mask[..., None]) + c_head_v * head_mask[..., None]

    r_col = (c_mid_r * (1.0 - t_col) + c_tail_r * t_col) * trail_fade[..., None]
    r_col = r_col * (1.0 - head_mask[..., None]) + c_head_r * head_mask[..., None]

    col = np.where(is_crimson[:, None, None], r_col, v_col)

    # Pick crisp code characters from GLYPH_RAMP indices 7..25 (/, \, |, +, *, #, %, @, M, W, &, 8, $, 0, 1)
    g_idx = rng.integers(7, 26, size=(n_streams, glyphs_per_stream)).astype(np.float32)
    spd = np.broadcast_to(s_spd[:, None], (n_streams, glyphs_per_stream))
    ph = np.broadcast_to(s_ph[:, None], (n_streams, glyphs_per_stream))
    sz_sc = rng.uniform(0.95, 1.45, size=(n_streams, glyphs_per_stream)).astype(np.float32) * (1.0 + 0.18 * head_mask)

    packed = np.stack(
        [
            px.ravel(), py.ravel(), pz.ravel(),
            col[..., 0].ravel(), col[..., 1].ravel(), col[..., 2].ravel(),
            g_idx.ravel(), spd.ravel(), ph.ravel(), sz_sc.ravel(),
        ],
        axis=-1,
    ).astype(np.float32)
    return packed


def build_master_cam_z_profile(audio: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray, float]:
    """
    Smooth continuous forward flight from Z = +2.68 -> crosses Z=0 at ~10.68s -> glides non-stop
    through the canyon until the giant ASCII Eyelid-Shutter blinks shut at 20.78s (decelerating smoothly
    while eyelids close so the camera is settled cleanly before reopening into Frame 0!).
    """
    dt = 1.0 / float(FPS)
    sub_sustain = gaussian_filter1d(audio["sub"], sigma=10.0)
    cam_z = np.zeros(N_FRAMES, dtype=np.float32)
    vel = np.zeros(N_FRAMES, dtype=np.float32)

    z = 2.68
    t_cross = 10.68
    crossed = False
    for i in range(N_FRAMES):
        t = i * dt
        sub_s = float(sub_sustain[i])

        v_base = 0.024
        in_pull = smootherstep(6.20, 8.45, t)
        in_crack = smootherstep(8.35, 9.02, t)
        in_flight = smootherstep(8.92, 12.50, t) ** 1.45
        # Keep cruising vividly all the way into the closing eyelid slit -> slow smoothly right as lids shut (20.2->20.85s)!
        out_decel = 1.0 - smootherstep(19.35, 20.85, t)

        v = v_base + (0.14 * in_pull + 0.38 * in_crack + (7.55 + 1.55 * sub_s) * in_flight) * out_decel
        cam_z[i] = z
        vel[i] = v
        if not crossed and z <= 0.0:
            t_cross = t
            crossed = True
        z -= v * dt

    return cam_z, vel, t_cross


def evaluate_master_choreography(
    t: float,
    audio: dict[str, np.ndarray],
    sub_sustain_arr: np.ndarray,
    f_idx: int,
    cam_z_prof: np.ndarray,
    vel_prof: np.ndarray,
    t_cross: float,
) -> dict:
    sub = float(audio["sub"][f_idx])
    sub_s = float(sub_sustain_arr[f_idx])
    flux = float(audio["flux"][f_idx])

    loop_edge_quiet = smoothstep(0.0, 0.35, t) * (1.0 - smoothstep(DURATION - 0.45, DURATION, t))

    # --- START EYE (0.00s -> 11.4s) ---
    if t < T_CUTOFF:
        panic = 0.22 + 0.78 * smootherstep(0.5, T_CUTOFF - 0.2, t)
    elif t < T_OPEN_START:
        panic = 0.88
    else:
        panic = 1.0

    yaw, pitch = 0.0, 0.0
    if t < T_CUTOFF:
        saccades = [
            (0.65, 0.98, -0.18,  0.07),
            (1.45, 1.72,  0.22, -0.09),
            (2.20, 2.46, -0.24, -0.10),
            (2.90, 3.12,  0.19,  0.12),
            (3.55, 3.76, -0.28,  0.06),
            (4.15, 4.35,  0.26, -0.11),
            (4.65, 4.82, -0.22,  0.14),
            (5.10, 5.26,  0.24, -0.07),
            (5.45, 5.62, -0.16,  0.09),
        ]
        for s0, s1, sy, sp in saccades:
            w = smoothstep(s0, s0 + 0.035, t) * (1.0 - smoothstep(s1 - 0.045, s1, t))
            yaw += sy * w
            pitch += sp * w
        trem = (0.014 + 0.034 * panic + 0.025 * flux) * smoothstep(0.05, 0.45, t)
        yaw += math.sin(t * 27.0) * trem + 0.012 * math.sin(t * 59.0) * panic * smoothstep(0.05, 0.45, t)
        pitch += math.cos(t * 23.0) * trem + 0.010 * math.cos(t * 63.0) * panic * smoothstep(0.05, 0.45, t)
    elif t < T_DROP:
        trem = 0.018 * smoothstep(T_OPEN_START, T_DROP, t)
        yaw = math.sin(t * 67.0) * trem
        pitch = math.cos(t * 73.0) * trem

    squeeze = 0.0
    if t < 2.58:
        lid_open = 0.78 + 0.08 * panic + 0.03 * math.sin(t * 4.5) * smoothstep(0.0, 0.35, t)
    elif t < 2.82:
        b_ph = math.sin(clamp((t - 2.58) / 0.24) * math.pi)
        lid_open = 0.84 * (1.0 - b_ph * 0.92)
        squeeze = 0.35 * b_ph
    elif t < T_CUTOFF:
        lid_open = lerp(0.84, 0.96, smoothstep(2.85, T_CUTOFF - 0.12, t)) + 0.022 * math.sin(t * 34.0) * panic
        squeeze = 0.25 * smoothstep(4.2, T_CUTOFF, t)
    elif t < T_CLOSED:
        u_cl = smootherstep(T_CUTOFF, T_CLOSED, t)
        hesit = 0.035 * math.sin(u_cl * math.pi) * math.sin(t * 32.0)
        lid_open = clamp(lerp(0.95, 0.0, u_cl) + hesit, 0.0, 1.0)
        squeeze = lerp(0.25, 1.0, smoothstep(T_CUTOFF, T_CLOSED, t))
    elif t < T_OPEN_START:
        lid_open = 0.0
        squeeze = 0.92 + 0.08 * math.sin(t * 24.0)
    elif t < T_OPEN_FULL:
        u_op = smootherstep(T_OPEN_START, T_OPEN_FULL, t)
        lid_open = lerp(0.0, 0.94, u_op)
        squeeze = lerp(0.92, 0.18, u_op)
    else:
        lid_open = 0.96
        squeeze = 0.14

    if t < T_CUTOFF:
        pupil_scale = lerp(1.00, 0.62, smootherstep(1.2, T_CUTOFF - 0.2, t)) + 0.05 * sub * smoothstep(0.0, 0.4, t)
    elif t < T_CRACK_1:
        pupil_scale = 0.64
    elif t < T_DROP:
        pupil_scale = lerp(0.64, 0.96, smoothstep(T_CRACK_1, T_DROP, t))
    else:
        pupil_scale = 0.98

    if t < T_CRACK_1:
        crack_grow = 0.0
    elif t < T_SILENCE:
        crack_grow = lerp(0.0, 0.44, smoothstep(T_CRACK_1, T_CRACK_1 + 0.075, t))
    elif t < T_CRACK_3:
        crack_grow = lerp(0.44, 0.84, smoothstep(T_SILENCE, T_SILENCE + 0.08, t))
    elif t < T_DROP:
        crack_grow = lerp(0.84, 1.00, smoothstep(T_CRACK_3, T_CRACK_3 + 0.07, t))
    else:
        crack_grow = 1.0

    crack_jolt = 0.0
    for c_t in [T_CRACK_1, T_SILENCE, T_CRACK_3]:
        if t >= c_t and t < c_t + 0.14:
            crack_jolt = max(crack_jolt, math.exp(-(t - c_t) * 24.0))

    shattered = smoothstep(T_DROP - 0.008, T_DROP + 0.045, t)
    shatter_t = max(0.0, t - T_DROP)
    tear_t = max(0.0, t - (T_DROP - 0.08))

    easter = 0.0
    for e_t in [T_SILENCE + 0.03, T_CRACK_3 + 0.03, T_DROP + 0.06]:
        if abs(t - e_t) < 0.055:
            easter = max(easter, 1.0 - abs(t - e_t) / 0.055)

    # --- GIANT EYELID-SHUTTER LOOP CLOSURE (19.15s -> 22.00s) ---
    # Instead of a small floating eye over bright spires, the full-frame curved ASCII Eyelids
    # start wide open OFF-SCREEN (lid_open = 2.60) and smoothly sweep DOWN & UP over the live 3D world,
    # blinking shut at 20.80s and reopening INTACT at 21.00s -> 22.00s to match Frame 0 PIXEL-FOR-PIXEL!
    use_shutter_eye = t >= 19.10
    if use_shutter_eye:
        end_plane_alpha = smoothstep(19.10, 19.35, t)
        if t < 20.82:
            # Giant eyelids & black lashes sweeping down from top & up from bottom over the live 3D world!
            u_shut = smootherstep(19.15, 20.82, t)
            # Ease briskly from off-screen (2.60 -> 0.95) then weighted organic blink shut (0.95 -> 0.0)!
            end_lid_open = lerp(2.60, 0.0, u_shut ** 0.72)
            end_squeeze = lerp(0.0, 0.88, smoothstep(19.90, 20.82, t))
            end_shutter_mode = 1.0
            end_panic = 0.30
        elif t < 21.02:
            # 100% closed trembling ASCII eyelids (3D world is completely gone behind them!)
            end_lid_open = 0.0
            end_squeeze = 0.85
            end_shutter_mode = 0.0
            end_panic = 0.22
        else:
            # Eyelids smoothly open back up COMPLETELY INTACT -> exact Frame-0 state!
            u_reopen = smootherstep(21.02, 21.96, t)
            end_lid_open = lerp(0.0, 0.78 + 0.08 * 0.22, u_reopen)
            end_squeeze = lerp(0.85, 0.0, u_reopen)
            end_shutter_mode = 0.0
            end_panic = 0.22
    else:
        end_plane_alpha = 0.0
        end_lid_open = 2.60
        end_squeeze = 0.0
        end_shutter_mode = 0.0
        end_panic = 0.22

    # --- CAMERA TRAJECTORY ---
    z_base = float(cam_z_prof[f_idx])
    vel = float(vel_prof[f_idx])
    vel_norm = clamp(vel / 8.0, 0.0, 1.2)

    in_world = smoothstep(t_cross - 0.35, t_cross + 1.10, t) * (1.0 - smootherstep(19.65, 20.82, t))

    if t < T_CUTOFF:
        eye_shake = (0.0045 + 0.0082 * panic + 0.0065 * flux) * loop_edge_quiet
    elif t < T_OPEN_START:
        eye_shake = 0.0032 * squeeze
    elif t < t_cross + 0.5:
        eye_shake = 0.0040 * (1.0 - smoothstep(t_cross - 0.35, t_cross + 0.5, t))
    else:
        eye_shake = 0.0

    drop_punch = 0.072 * math.exp(-shatter_t * 6.8) * math.sin(shatter_t * 28.0) if t >= T_DROP else 0.0
    sub_trem = 0.0052 * sub_s * in_world

    sx = (
        math.sin(t * 31.0) * eye_shake
        + math.sin(t * 61.0) * eye_shake * 0.35
        + math.sin(t * 95.0) * 0.010 * crack_jolt
        + math.sin(t * 47.0) * sub_trem
        + drop_punch * 0.32
    )
    sy = (
        math.cos(t * 27.0) * eye_shake
        + math.cos(t * 53.0) * eye_shake * 0.35
        + math.cos(t * 89.0) * 0.010 * crack_jolt
        + math.cos(t * 41.0) * sub_trem
        + drop_punch * 0.24
    )

    # Weave through the canyon, then smoothly level out dead-center (x=0, y=0, roll=0, fov=48) right as lids shut!
    weave_env = smoothstep(t_cross - 0.10, t_cross + 1.80, t) * (1.0 - smootherstep(19.20, 20.80, t))
    x_pos = 0.68 * math.sin((t - t_cross) * 0.52) * weave_env + sx
    y_pos = -1.65 * weave_env + 0.18 * math.sin((t - t_cross) * 0.70) * weave_env + sy
    z_pos = z_base + 0.032 * math.exp(-shatter_t * 8.0) * (1.0 if t >= T_DROP else 0.0) - 0.024 * crack_jolt

    cam_pos = np.array([x_pos, y_pos, z_pos], dtype=np.float32)

    look_x = 0.38 * math.sin((t - t_cross + 0.55) * 0.52) * weave_env + sx * 0.45
    look_y = y_pos + 3.15 * weave_env + sy * 0.45
    cam_target = np.array([look_x, look_y, z_pos - 10.0], dtype=np.float32)

    pre_tighten = -2.2 * smoothstep(T_OPEN_START, T_DROP, t) * (1.0 - smoothstep(T_DROP, T_DROP + 0.35, t))
    drop_kick_fov = 3.6 * math.exp(-shatter_t * 4.4) if t >= T_DROP else 0.0
    fov = 48.0 + pre_tighten + drop_kick_fov + 13.0 * clamp(vel_norm, 0.0, 1.0) * in_world + 2.2 * sub_s * in_world

    roll = (
        0.008 * math.sin(t * 17.0) * panic * (1.0 if t < T_CUTOFF else 0.0) * loop_edge_quiet
        - 0.052 * math.cos((t - t_cross) * 0.52) * weave_env
    )
    up_vec = np.array([math.sin(roll), math.cos(roll), 0.0], dtype=np.float32)

    # --- VISIBILITY & FX ---
    start_plane_alpha = 1.0 - smoothstep(t_cross - 0.30, t_cross + 0.16, t)
    shard_alpha = smoothstep(T_DROP - 0.005, T_DROP + 0.02, t) * (1.0 - smoothstep(12.8, 14.5, t))

    world_in = smoothstep(T_DROP, T_DROP + 0.48, t) * (0.38 + 0.62 * smootherstep(T_DROP + 0.40, t_cross + 0.85, t))
    # 3D world stays 100% vivid inside the narrowing eyelid slit right until the lids close completely at 20.82s!
    world_out = 1.0 - smoothstep(20.68, 20.85, t)
    world_vis = world_in * world_out

    bridge_rain_vis = smoothstep(T_DROP + 0.05, T_DROP + 0.55, t) * (1.0 - smoothstep(t_cross + 0.4, t_cross + 1.8, t))
    ascii_bridge = smoothstep(T_DROP, T_DROP + 0.35, t) * (1.0 - smoothstep(t_cross - 0.15, t_cross + 1.35, t))

    drip_amt = smoothstep(t_cross - 0.5, t_cross + 1.1, t) * (1.0 - smootherstep(19.6, 20.75, t)) * (0.60 + 0.25 * sub_s)
    speed_fx = smoothstep(0.16, 0.88, vel_norm) * in_world

    # Sustained long-sub-bass effects (ZERO 5x pulsing!)
    glitch = crack_jolt * 0.72
    if t >= T_DROP and shatter_t < 0.46:
        glitch = max(glitch, math.exp(-shatter_t * 7.2) * 0.90)

    bass_warp = (0.35 + 0.82 * sub_s) * smoothstep(T_DROP + 0.2, t_cross + 0.6, t) * (1.0 - smootherstep(19.8, 20.85, t))

    edge_glow = (
        0.18 * smoothstep(T_CRACK_1, T_DROP, t)
        + 0.45 * crack_jolt
        + (0.28 + 0.32 * sub_s) * smoothstep(T_DROP - 0.02, T_DROP + 0.35, t) * (1.0 - smootherstep(19.9, 20.85, t))
    )
    edge_glow = clamp(edge_glow, 0.0, 1.0)

    flare = 0.38 * crack_jolt
    if t >= T_DROP:
        flare += 1.25 * math.exp(-shatter_t * 3.8)
        flare += (0.20 + 0.26 * sub_s) * smoothstep(T_DROP + 0.15, T_DROP + 0.85, t) * (1.0 - smootherstep(19.8, 20.85, t))
    flare = clamp(flare, 0.0, 1.40)

    halo_amt = 0.14 + (0.08 + 0.10 * sub_s) * in_world
    cam_blur = clamp(0.45 * crack_jolt + (0.88 * math.exp(-shatter_t * 5.2) if t >= T_DROP else 0.0), 0.0, 0.92)

    ca = 0.0018 + (0.0036 * panic + 0.0048 * flux) * (1.0 if t < T_CUTOFF else 0.20) * loop_edge_quiet + 0.010 * crack_jolt
    if t >= T_DROP:
        ca += 0.020 * math.exp(-shatter_t * 5.0) + (0.0028 + 0.0034 * sub_s) * in_world

    flash = (
        0.78 * math.exp(-shatter_t * 24.0)
        if t >= T_DROP
        else (0.28 * crack_jolt if t >= T_CRACK_1 else (0.14 * math.exp(-(t - T_CUTOFF) * 18.0) if T_CUTOFF <= t < T_CUTOFF + 0.25 else 0.0))
    )

    return {
        "sub": sub, "sub_s": sub_s, "flux": flux,
        "yaw": yaw, "pitch": pitch, "lid_open": lid_open, "squeeze": squeeze, "panic": panic,
        "pupil_scale": pupil_scale, "crack_grow": crack_grow, "shattered": shattered,
        "shatter_t": shatter_t, "tear_t": tear_t, "easter": easter,
        "use_shutter_eye": use_shutter_eye, "end_plane_alpha": end_plane_alpha,
        "end_lid_open": end_lid_open, "end_squeeze": end_squeeze,
        "end_shutter_mode": end_shutter_mode, "end_panic": end_panic,
        "cam_pos": cam_pos, "cam_target": cam_target, "up_vec": up_vec, "fov": fov,
        "start_plane_alpha": start_plane_alpha, "shard_alpha": shard_alpha,
        "world_vis": world_vis, "bridge_rain_vis": bridge_rain_vis, "ascii_bridge": ascii_bridge,
        "drip_amt": drip_amt, "speed_fx": speed_fx,
        "glitch": glitch, "bass_warp": bass_warp, "edge_glow": edge_glow, "flare": flare,
        "halo_amt": halo_amt, "cam_blur": cam_blur,
        "ca": ca, "flash": flash,
    }



FULLSCREEN_VS = '\n#version 330 core\nin vec2 in_pos;\nout vec2 v_uv;\nvoid main() {\n    v_uv = in_pos * 0.5 + 0.5;\n    gl_Position = vec4(in_pos, 0.0, 1.0);\n}\n'



MASTER_EYE_FS = "\n#version 330 core\nin vec2 v_uv;\nout vec4 fragColor;\n\nuniform float u_time;\nuniform float u_yaw;         // 3D eyeball yaw rotation (radians)\nuniform float u_pitch;       // 3D eyeball pitch rotation (radians)\nuniform float u_lid_open;    // 0.0 = tightly squeezed shut, 0.78 = tense, 0.96 = wide-eyed sanpaku panic!\nuniform float u_squeeze;     // 0.0..1.0 facial squint / agonizing squeeze tension (scrunches wrinkles & brow!)\nuniform float u_panic;       // 0.0..1.0 escalating terror (furrows inner brow, tightens lower lid tic, intensifies veins!)\nuniform float u_pupil_scale; // dynamic muscular pupil constriction (pinpoint during panic!)\nuniform float u_crack_grow;  // 0.0 = intact, 1.0 = full Ref-1 broken glass plates STRICTLY inside open eyeball!\nuniform float u_shattered;   // 0.0 = intact center, 1.0 = jagged polygonal central hole blown open!\nuniform float u_sub;\nuniform float u_aspect;\nuniform float u_shutter_mode;      // 1920.0 / 1080.0 = 1.77778\n\nfloat hash21(vec2 p) {\n    p = fract(p * vec2(234.34, 435.345));\n    p += dot(p, p + 34.23);\n    return fract(p.x * p.y);\n}\n\nfloat noise(vec2 p) {\n    vec2 i = floor(p);\n    vec2 f = fract(p);\n    f = f * f * (3.0 - 2.0 * f);\n    return mix(\n        mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),\n        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),\n        f.y\n    );\n}\n\nfloat fbm(vec2 p) {\n    float v = 0.0;\n    float a = 0.5;\n    mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);\n    for (int i = 0; i < 5; i++) {\n        v += a * noise(p);\n        p = rot * p * 2.03 + vec2(13.7, 29.3);\n        a *= 0.5;\n    }\n    return v;\n}\n\n// Exact straight-edged jagged broken-glass cavity polygon (Ref-1!) in spherical iris (du, dv) coords\nfloat sdJaggedGlassHole(vec2 p) {\n    const int N = 11;\n    vec2 v[11] = vec2[11](\n        vec2( 0.215,  0.048),\n        vec2( 0.130,  0.175),\n        vec2( 0.032,  0.108),\n        vec2(-0.072,  0.245),\n        vec2(-0.168,  0.102),\n        vec2(-0.248,  0.026),\n        vec2(-0.128, -0.072),\n        vec2(-0.192, -0.205),\n        vec2(-0.022, -0.128),\n        vec2( 0.102, -0.228),\n        vec2( 0.155, -0.068)\n    );\n    float d = dot(p - v[0], p - v[0]);\n    float s = 1.0;\n    for (int i = 0, j = N - 1; i < N; j = i, i++) {\n        vec2 e = v[j] - v[i];\n        vec2 w = p - v[i];\n        vec2 b = w - e * clamp(dot(w, e) / dot(e, e), 0.0, 1.0);\n        d = min(d, dot(b, b));\n        bvec3 cond = bvec3(p.y >= v[i].y, p.y < v[j].y, e.x * w.y > e.y * w.x);\n        if (all(cond) || all(not(cond))) s *= -1.0;\n    }\n    return s * sqrt(d);\n}\n\n// Realistic Ref-1 Broken Glass Fracture System:\n// Returns vec4(dark_fissure_line, bright_specular_bevel, facet_shade_tilt, refraction_uv_shift)\n// Strictly OUTSIDE the black pupil and strictly INSIDE open eyelids — authentic jagged glass plates!\nvec4 ref1GlassFracture(vec2 dp, float grow, float pupilR) {\n    if (grow <= 0.001) return vec4(0.0);\n    float r = length(dp);\n    float ang = atan(dp.y, dp.x);\n    float polyD = sdJaggedGlassHole(dp);\n\n    // Fractures originate from the jagged inner cavity/pupil rim & radiate outward across iris & sclera\n    float outsideCore = smoothstep(pupilR * 0.80, pupilR * 1.04, r);\n    float maxReach = mix(pupilR * 1.15, 1.05, grow);\n    float reachMask = smoothstep(maxReach + 0.06, maxReach - 0.08, r) * outsideCore;\n\n    float darkLine = 0.0;\n    float brightEdge = 0.0;\n\n    // 14 irregular branching primary glass fracture rays with staggered rapid outward propagation!\n    float rayAngles[14] = float[14](\n        -3.02, -2.54, -2.18, -1.62, -1.18, -0.74, -0.22,\n         0.19,  0.64,  1.08,  1.46,  1.98,  2.42,  2.85\n    );\n    float sectorIdx = 0.0;\n    for (int i = 0; i < 14; i++) {\n        float fi = float(i);\n        float a0 = rayAngles[i];\n        if (ang > a0) sectorIdx = fi + 1.0;\n\n        // Staggered wave launch: 5 primary rays snap out FIRST (grow 0.0->0.45), remaining 9 whip out on SNAP 2!\n        float isPrimary = step(0.5, mod(fi, 3.0) < 0.5 ? 1.0 : 0.0);\n        float rayStart = mix(0.36, 0.0, isPrimary) + hash21(vec2(fi, 4.7)) * 0.10;\n        float localGrow = clamp((grow - rayStart) / max(0.24, 0.55 - rayStart * 0.4), 0.0, 1.0);\n        if (localGrow <= 0.001) continue;\n\n        // Sharp piecewise-linear kinked fracture path\n        float kink = (noise(vec2(floor(r * 7.5), fi * 9.1)) - 0.5) * 0.085 * smoothstep(pupilR, 0.58, r);\n        float dAng = atan(sin(ang - (a0 + kink)), cos(ang - (a0 + kink)));\n        float signedArc = dAng * max(r, 0.09);\n        float maxRayLen = mix(0.48, 0.98, hash21(vec2(fi, 11.7)));\n        float curTipR = mix(pupilR * 0.95, maxRayLen, localGrow);\n        float rMask = smoothstep(curTipR + 0.025, curTipR - 0.020, r);\n\n        // Bright propagating fracture-tip spark while crack is actively shooting outward!\n        float tipActive = smoothstep(0.02, 0.15, localGrow) * (1.0 - smoothstep(0.88, 1.0, localGrow));\n        float tipSpark = exp(-pow((r - curTipR) / 0.045, 2.0)) * smoothstep(0.014, 0.002, abs(signedArc)) * tipActive;\n\n        // Dual-tone 3D glass fracture bevel: razor-DARK fissure + blazing SILVER-WHITE edge!\n        float wDark = mix(0.0068, 0.0028, smoothstep(0.16, 0.72, r));\n        float wSpec = mix(0.0055, 0.0020, smoothstep(0.16, 0.72, r));\n        float dDark = smoothstep(wDark, wDark * 0.12, abs(signedArc));\n        float dSpec = smoothstep(wSpec, wSpec * 0.10, abs(signedArc - wDark * 0.95));\n\n        darkLine = max(darkLine, dDark * rMask);\n        brightEdge = max(brightEdge, max(dSpec * rMask, tipSpark * 1.45));\n\n        // Secondary diagonal splinter fork snapping off once primary ray passes forkR!\n        if (hash21(vec2(fi, 53.2)) > 0.35) {\n            float forkR = 0.24 + 0.12 * hash21(vec2(fi, 71.4));\n            if (r > forkR && curTipR > forkR) {\n                float forkSide = (hash21(vec2(fi, 83.1)) > 0.5) ? 0.34 : -0.34;\n                float forkA = a0 + kink + forkSide * (r - forkR) * 1.45;\n                float fArc = abs(atan(sin(ang - forkA), cos(ang - forkA))) * r;\n                float fTip = min(curTipR * 0.92, maxRayLen * 0.85);\n                float fMask = smoothstep(fTip + 0.02, fTip - 0.02, r) * smoothstep(forkR, forkR + 0.03, r);\n                darkLine = max(darkLine, smoothstep(0.0042, 0.0008, fArc) * fMask * 0.90);\n                brightEdge = max(brightEdge, smoothstep(0.0038, 0.0008, abs(fArc - 0.0038)) * fMask * 0.90);\n            }\n        }\n    }\n\n    // Iconic Ref-1 stepped tangential cross-cracks snapping in during SNAP 2 -> SNAP 3 (grow 0.45 -> 0.95)!\n    float secHash = hash21(vec2(sectorIdx, 29.4));\n    float ringBand = 0.0;\n    for (int k = 0; k < 4; k++) {\n        float fk = float(k);\n        float ringR = 0.22 + fk * 0.095 + (hash21(vec2(sectorIdx, 41.0 + fk * 7.0)) - 0.5) * 0.042;\n        if (r > ringR) ringBand += 1.0;\n        float hasCross = step(0.24, hash21(vec2(sectorIdx, 61.0 + fk * 13.0)));\n        float tiltOff = (hash21(vec2(sectorIdx, 97.0 + fk * 5.0)) - 0.5) * 0.032 * sin(ang * 3.0);\n        float dRing = (r - (ringR + tiltOff));\n        float cGrow = smoothstep(0.42 + fk * 0.11, 0.56 + fk * 0.11, grow);\n        darkLine = max(darkLine, smoothstep(0.0052, 0.0010, abs(dRing)) * hasCross * cGrow * 0.95);\n        brightEdge = max(brightEdge, smoothstep(0.0045, 0.0008, abs(dRing - 0.0042)) * hasCross * cGrow * 0.95);\n    }\n\n    // Final central polygonal seam snapping into place right before BOOM (SNAP 3: grow 0.78 -> 1.0)!\n    float cavityGrow = smoothstep(0.76, 0.96, grow);\n    darkLine = max(darkLine, smoothstep(0.0078, 0.0012, abs(polyD)) * cavityGrow * 0.98);\n    brightEdge = max(brightEdge, smoothstep(0.0068, 0.0010, abs(polyD - 0.006)) * cavityGrow * 1.25);\n\n    // Per-shard 3D facet tilt & refractive displacement kick in sharply once the glass plates break apart!\n    float plateShift = smoothstep(0.45, 0.98, grow);\n    float shardId = hash21(vec2(sectorIdx + ringBand * 17.0, 109.3));\n    float facetTilt = (shardId - 0.5) * 0.58 * plateShift * reachMask;\n    float refractOff = (hash21(vec2(sectorIdx + ringBand * 23.0, 149.7)) - 0.5) * 0.044 * plateShift * reachMask;\n\n    return vec4(darkLine * reachMask, brightEdge * reachMask, facetTilt, refractOff);\n}\n\nvoid main() {\n    // Wide iconic crimson_eye.py framing: eye spans ~96% of 1080px phone width!\n    vec2 centered = (v_uv - 0.5) * 2.0;\n    float ax = centered.x * 1.50;\n    float ay = -centered.y * 1.50 * u_aspect; // +ay is DOWN\n\n    // --- DRAMATIC 13-DEGREE GOTHIC TILT (left corner higher, right corner lower — exact Screenshot 2 angle!) ---\n    float cosT = 0.974, sinT = 0.225;\n    float tiltX = ax * cosT + ay * sinT;\n    float tiltY = -ax * sinT + ay * cosT;\n\n    // --- 1. TRUE 3D SPHERICAL EYEBALL PROJECTION (tilted cleanly with face!) ---\n    float rSphere = 1.26;\n    float r2 = tiltX * tiltX + tiltY * tiltY;\n    float nz = sqrt(max(0.0, rSphere * rSphere - r2)) / rSphere;\n    float nx = tiltX / rSphere;\n    float ny = tiltY / rSphere;\n\n    float cy = cos(-u_yaw), sy = sin(-u_yaw);\n    float cp = cos(u_pitch), sp = sin(u_pitch);\n\n    float x1 = nx * cy + nz * sy;\n    float z1 = -nx * sy + nz * cy;\n    float y2 = ny * cp - z1 * sp;\n    float z2 = ny * sp + z1 * cp;\n\n    float projScale = 0.58 / max(0.36, z2 + 0.50);\n    vec2 dpBase = vec2(x1 * projScale, y2 * projScale);\n\n    float irisOuter = 0.355;\n    float pupilR = 0.145 * u_pupil_scale;\n\n    // Realistic Ref-1 glass fractures + per-shard refractive offset!\n    vec4 frac = ref1GlassFracture(dpBase, u_crack_grow, pupilR);\n    float crackDark = frac.x;\n    float crackBright = frac.y;\n    float facetTilt = frac.z;\n    vec2 dp = dpBase + vec2(frac.w, -frac.w * 0.72);\n\n    float rad = length(dp);\n    float ang = atan(dp.y, dp.x);\n\n    // Muscular iris constriction warp (intense during pinpoint panic!)\n    float warpZone = smoothstep(irisOuter, 0.06, rad);\n    float radWarped = (rad < irisOuter)\n        ? rad * (1.0 + warpZone * (1.0 / max(0.42, u_pupil_scale) - 1.0) * 0.54)\n        : rad;\n\n    // --- 1A. BRIGHT CRISP SCLERA + PANIC BLOOD VESSELS ---\n    float veinStrength = 0.55 + 0.45 * u_panic;\n    float veins = pow(abs(sin(ang * 13.0 + fbm(dp * 6.5) * 4.2)), 9.0) * smoothstep(irisOuter + 0.015, irisOuter + 0.22, rad);\n    float veins2 = pow(abs(cos(ang * 23.0 - fbm(dp * 10.0) * 3.5)), 11.0) * smoothstep(irisOuter + 0.08, irisOuter + 0.32, rad);\n    float scleraShade = clamp(0.98 - (rad - irisOuter) * 0.48 - 0.18 * (1.0 - nz), 0.34, 1.0);\n    vec3 scleraCol = vec3(0.95, 0.93, 1.00) * scleraShade;\n    scleraCol = mix(scleraCol, vec3(0.88, 0.12, 0.26), clamp((veins * 0.68 + veins2 * 0.45) * veinStrength, 0.0, 0.85));\n\n    // --- 1B. ORGANIC HYPER-DETAILED IRIS (Ref-1 Obsidian-Violet-Silver + Broken Facet Shading!) ---\n    float rNorm = clamp(radWarped / irisOuter, 0.0, 1.0);\n    vec2 dirU = vec2(cos(ang), sin(ang));\n    float warpF = fbm(dirU * 3.2 + vec2(rNorm * 2.8, 1.3));\n    float fibersLo = fbm(dirU * 6.5 + vec2(rNorm * 3.2, warpF * 2.6));\n    float fibersHi = fbm(dirU * 14.0 - vec2(rNorm * 5.0, warpF * 3.2));\n    float fineStreaks = noise(vec2(ang * 24.0 + warpF * 4.5, rNorm * 6.5));\n    float collarette = exp(-pow((rNorm - (0.52 + 0.08 * (warpF - 0.5))) / 0.14, 2.0));\n    float crypts = smoothstep(0.42, 0.78, fbm(dirU * 4.2 * (0.8 + rNorm * 1.8) + vec2(5.2, 2.1)));\n    float lowerGlow = smoothstep(0.35, -0.30, dp.y) * 0.20;\n\n    float stroma = clamp(0.18 + 0.44 * fibersLo + 0.22 * fibersHi + 0.16 * fineStreaks + 0.24 * collarette + lowerGlow - 0.28 * crypts, 0.0, 1.0);\n    // Apply per-shard glass facet brightness tilt when cracked (authentic Ref-1 broken glass wedges!)\n    stroma = clamp(stroma + facetTilt * 0.48, 0.04, 1.0);\n\n    vec3 cDark   = vec3(0.14, 0.06, 0.28);\n    vec3 cViolet = vec3(0.54, 0.34, 0.86);\n    vec3 cSilver = vec3(0.84, 0.81, 0.96);\n    vec3 cIce    = vec3(0.96, 0.94, 1.04);\n\n    vec3 irisCol = mix(cDark, cViolet, smoothstep(0.10, 0.48, stroma));\n    irisCol = mix(irisCol, cSilver, smoothstep(0.44, 0.78, stroma));\n    irisCol = mix(irisCol, cIce, smoothstep(0.76, 0.96, stroma));\n\n    // Inner crimson stress aura near pupil rim (intensifies with panic & fracture!)\n    float innerFire = exp(-pow((rNorm - 0.44) / 0.15, 2.0)) * (0.20 + 0.30 * u_panic + 0.38 * u_crack_grow) * fibersLo;\n    irisCol = mix(irisCol, vec3(0.92, 0.14, 0.30), clamp(innerFire * 1.15, 0.0, 0.72));\n\n    // BOLD CRISP BLACK LIMBAL RING (breaks & shifts across glass cracks automatically via `rad`!)\n    float limbalMask = smoothstep(0.036, 0.011, abs(rad - irisOuter));\n\n    // Oversized Deep Pitch-Black Pupil (constricts tight to pinpoint during terror/panic!)\n    float pupEdge = pupilR + (fibersLo - 0.5) * 0.009;\n    float pupilMask = smoothstep(pupEdge + 0.009, pupEdge - 0.007, rad);\n\n    float irisMask = smoothstep(irisOuter + 0.008, irisOuter - 0.008, rad);\n    vec3 eyeCol = mix(scleraCol, irisCol, irisMask);\n    // Apply subtle facet tilt to cracked sclera wedges too!\n    eyeCol *= (1.0 + facetTilt * 0.38 * (1.0 - irisMask));\n    eyeCol = mix(eyeCol, vec3(0.015, 0.006, 0.030), limbalMask * 0.96);\n    eyeCol = mix(eyeCol, vec3(0.004, 0.002, 0.008), pupilMask);\n\n    // Wet Corneal Specular Catchlights\n    float spec1 = exp(-((tiltX + 0.20 - u_yaw * 0.42) * (tiltX + 0.20 - u_yaw * 0.42) + (tiltY + 0.16 - u_pitch * 0.42) * (tiltY + 0.16 - u_pitch * 0.42)) / 0.0075);\n    float spec2 = 0.85 * exp(-((tiltX - 0.22 - u_yaw * 0.34) * (tiltX - 0.22 - u_yaw * 0.34) + (tiltY - 0.11 - u_pitch * 0.34) * (tiltY - 0.11 - u_pitch * 0.34)) / 0.0032);\n    float pupGlint = 0.70 * exp(-((tiltX - 0.02 - u_yaw * 0.40) * (tiltX - 0.02 - u_yaw * 0.40) + (tiltY - 0.08 - u_pitch * 0.40) * (tiltY - 0.08 - u_pitch * 0.40)) / 0.0042);\n    float glint = clamp(spec1 + spec2 + pupGlint, 0.0, 1.15) * (1.0 - 0.82 * u_shattered);\n    eyeCol += vec3(1.10, 1.08, 1.18) * glint;\n\n    // Apply DUAL-TONE Ref-1 Glass Cracks strictly onto the eyeball:\n    // First carve the razor-DARK black fissure line, THEN paint the sharp SILVER-WHITE specular glass edge right next to it!\n    eyeCol = mix(eyeCol, vec3(0.012, 0.006, 0.024), clamp(crackDark * 0.95, 0.0, 1.0));\n    vec3 bevelCol = mix(vec3(1.16, 1.12, 1.32), vec3(1.38, 0.22, 0.34), u_shattered * 0.38);\n    eyeCol = mix(eyeCol, bevelCol, clamp(crackBright * 0.88, 0.0, 1.0));\n\n    // --- 2. EXPRESSIVE WIDE ALMOND EYELIDS WITH PANIC TIC & SLOW AGONIZING SQUEEZE ---\n    float gazeLidShift = u_pitch * 0.25;\n    float arch = pow(clamp(1.0 - pow(tiltX / 1.45, 2.0), 0.0, 1.0), 0.65);\n\n    // Subtle spasmodic lower-eyelid tic during escalating panic!\n    float lowerTic = 0.032 * u_panic * pow(max(0.0, sin(u_time * 21.0) * sin(u_time * 7.3)), 3.0) * arch;\n    // Slight panic upper-lid retraction (exposing upper white sclera in wide-eyed terror!)\n    float lidMeetY = 0.08 * arch;\n    float openUpperTarget = -0.86 * arch + gazeLidShift * 0.50;\n    float openLowerTarget =  0.72 * arch + gazeLidShift * 0.26 - lowerTic;\n\n    float shutterBoost = max(0.0, u_lid_open - 1.0);\n    float upperY = mix(lidMeetY, openUpperTarget, min(u_lid_open, 1.0)) - 2.35 * shutterBoost;\n    float lowerY = mix(lidMeetY, openLowerTarget, min(u_lid_open, 1.0)) + 2.35 * shutterBoost;\n\n    float dUpper = tiltY - upperY;\n    float dLower = lowerY - tiltY;\n    float insideX = mix(smoothstep(1.47, 1.40, abs(tiltX)), 1.0, clamp(shutterBoost * 2.5, 0.0, 1.0));\n    float insideLids = smoothstep(-0.014, 0.018, dUpper) * smoothstep(-0.014, 0.018, dLower) * insideX;\n    insideLids *= smoothstep(0.022, 0.070, u_lid_open);\n\n    float lidShadow = smoothstep(0.0, 0.14, dUpper) * smoothstep(0.0, 0.06, dLower);\n    eyeCol *= (0.28 + 0.72 * lidShadow);\n\n    // --- 3. SCULPTED LIVING FACE AROUND THE EYE (Visible Facial Anatomy + Moving Wrinkles & Panic Furrow!) ---\n    // Facial skin physically compresses/stretches dynamically with `u_lid_open`, `u_squeeze`, and `u_panic`!\n    // Left side (tiltX < 0) = inner nose bridge / inner brow; Right side (tiltX > 0) = outer temple / crow's feet!\n    float skinStretchY = tiltY + (0.76 - u_lid_open) * 0.16 * sign(tiltY - lidMeetY) * insideX;\n    float skGrain = fbm(vec2(tiltX * 2.8, skinStretchY * 3.2) + vec2(1.4, 2.7));\n    float skPores = noise(vec2(tiltX * 16.0, skinStretchY * 18.0));\n\n    // 3A. Upper Eyelid Skin & Palpebral Crease (moves dynamically down with upper lid as eye closes!)\n    float upperFoldY = upperY - (0.20 + 0.14 * (1.0 - u_lid_open)) * arch - 0.06;\n    float upperLidSkin = smoothstep(upperFoldY - 0.05, upperFoldY + 0.16, tiltY) * step(tiltY, upperY + 0.04) * insideX;\n    float palpebralCrease = exp(-pow((tiltY - upperFoldY) / 0.055, 2.0)) * insideX;\n\n    // 3B. Sculpted Eyebrow Arch & Panic Inner-Brow Furrow!\n    // During panic/squeeze, inner brow (tiltX < 0) pulls UP & INWARD (classic distressed terror arch!)\n    float panicBrowLift = -0.14 * u_panic * exp(-pow((tiltX + 0.75) / 0.65, 2.0)) + 0.12 * u_squeeze;\n    float browCurveY = -0.96 - 0.24 * cos(clamp(tiltX * 1.15, -1.5, 1.5)) + panicBrowLift;\n    float browBoneLight = exp(-pow((tiltY - (browCurveY + 0.22)) / 0.22, 2.0)) * smoothstep(1.85, 0.10, abs(tiltX));\n    float browHairBand = exp(-pow((tiltY - browCurveY) / 0.13, 2.0)) * smoothstep(1.55, 0.20, abs(tiltX));\n    float browHairs = smoothstep(0.30, 0.75, fbm(vec2(tiltX * 12.0 + tiltY * 5.0, tiltY * 26.0)));\n    float browDark = browHairBand * (0.55 + 0.45 * browHairs);\n\n    // Forehead / Glabella Panic Furrow Lines (deepen & twitch above inner brow when panicking or squeezing!)\n    float glabellaZone = exp(-pow((tiltX + 0.95) / 0.55, 2.0)) * exp(-pow((tiltY - (browCurveY - 0.15)) / 0.45, 2.0));\n    float glabellaWaves = pow(0.5 + 0.5 * sin((tiltX * 13.0 - tiltY * 4.5) + u_squeeze * 2.2), 2.5);\n    float panicFurrow = glabellaZone * glabellaWaves * (0.28 + 0.72 * max(u_panic, u_squeeze));\n\n    // 3C. Prominent Cheekbone & Dynamic Under-Eye Bags / Tension Wrinkles (compress upward when squeezing!)\n    float cheekPush = -0.14 * u_squeeze;\n    float cheekDome = exp(-pow((tiltY - (lowerY + 0.44 + cheekPush)) / 0.48, 2.0)) * smoothstep(1.90, 0.0, abs(tiltX - 0.10));\n    // Curved under-eye tension wrinkles following lower lid contour — deepen strongly with panic & squeeze!\n    float dyLower = tiltY - lowerY;\n    float underEyeZone = smoothstep(0.02, 0.14, dyLower) * smoothstep(0.68, 0.18, dyLower) * smoothstep(1.50, 0.20, abs(tiltX));\n    float wrinkleFreq = 22.0 + 10.0 * u_squeeze;\n    float underWrinkles = pow(0.5 + 0.5 * cos((dyLower - 0.08 * arch + cheekPush * 0.5) * wrinkleFreq), 3.0) * underEyeZone;\n    float underWrinkleDepth = underWrinkles * (0.38 + 0.62 * max(u_panic * 0.75, u_squeeze));\n\n    // 3D. Outer Temple Crow's-Feet Wrinkles (fanning radially from outer corner tiltX > +1.15 — flare on squint/panic!)\n    vec2 cfP = vec2(tiltX - 1.38, tiltY - lidMeetY * 0.5);\n    float cfR = length(cfP);\n    float cfAng = atan(cfP.y, cfP.x);\n    float cfZone = smoothstep(0.05, 0.22, cfR) * smoothstep(0.75, 0.25, cfR) * smoothstep(-0.9, 0.2, cos(cfAng));\n    float cfLines = pow(0.5 + 0.5 * cos(cfAng * 9.0 + cfR * 3.5), 3.2) * cfZone * (0.30 + 0.70 * max(u_panic * 0.65, u_squeeze));\n\n    // 3E. Subtle Illuminated Nose Bridge Plane on inner side (tiltX < -0.95) — immediately anchors this as a REAL FACE!\n    float noseBridge = exp(-pow((tiltX + 1.32) / 0.34, 2.0)) * exp(-pow((tiltY - 0.22) / 0.85, 2.0)) * 0.62;\n\n    // 3F. Closed Eyelid Anatomical Dome & Trembling Crease (smooth organic squeezed lid, NO bright sliver!)\n    float closedAmt = smoothstep(0.32, 0.01, u_lid_open);\n    float closedDome = exp(-pow((tiltY - (lidMeetY - 0.30 * arch)) / 0.36, 2.0)) * smoothstep(1.52, 0.15, abs(tiltX)) * closedAmt * 0.62;\n    float closedSeam = exp(-pow((tiltY - lidMeetY) / 0.075, 2.0)) * insideX * closedAmt;\n\n    // Combine sculpted facial lighting — clearly readable face planes (brow, nose bridge, cheekbone, moving wrinkles!)\n    float upperSkinWeight = (0.48 + 0.12 * u_lid_open) * (1.0 - 0.55 * closedAmt);\n    float faceLit = (\n        upperLidSkin * upperSkinWeight\n        + browBoneLight * 0.86\n        + cheekDome * 0.92\n        + noseBridge * 1.25\n        + closedDome\n    ) * (0.56 + 0.56 * skGrain) + skPores * 0.09;\n\n    // Carve moving dark anatomical wrinkles, creases, crow's feet, and dark furrowed eyebrow into the lit face!\n    faceLit *= (1.0 - 0.78 * palpebralCrease);\n    faceLit *= (1.0 - 0.86 * browDark);\n    faceLit *= (1.0 - 0.76 * underWrinkleDepth);\n    faceLit *= (1.0 - 0.82 * cfLines);\n    faceLit *= (1.0 - 0.78 * panicFurrow);\n    faceLit *= (1.0 - 0.96 * closedSeam);\n\n    // Highlighted ridge right beside each tension wrinkle so wrinkle compression POPS in ASCII!\n    float wrinkleRim = (underWrinkleDepth * 0.34 + cfLines * 0.32 + panicFurrow * 0.28);\n\n    // High-contrast gothic chiaroscuro face palette (deep obsidian -> rich violet-indigo -> crisp silver-white face highlights!)\n    float fWhite = smoothstep(0.54, 0.80, faceLit + wrinkleRim);\n    float fViolet = smoothstep(0.15, 0.56, faceLit) * (1.0 - fWhite * 0.52);\n    vec3 skinCol = vec3(0.006, 0.003, 0.012)\n                 + vec3(0.46, 0.28, 0.70) * fViolet * 0.82\n                 + vec3(0.86, 0.82, 0.95) * fWhite * 0.86;\n    // Slight panic crimson flush along the strained lower cheekbone / eye socket!\n    skinCol += vec3(0.32, 0.04, 0.10) * u_panic * (underEyeZone + cfZone) * fViolet;\n\n    // Sweeping bold black ink lashes framing the eye clearly against the lit upper lid & cheek!\n    float openLashFade = smoothstep(0.04, 0.30, u_lid_open);\n    float lashUWave = sin(tiltX * 26.0 + fbm(vec2(tiltX * 5.5, tiltY * 5.5)) * 4.8);\n    float lashUMask = step(tiltY, upperY + 0.03) * step(upperY - 0.38, tiltY) * insideX\n                    * smoothstep(0.28 + (upperY - tiltY) * 1.75, 0.54 + (upperY - tiltY) * 1.75, lashUWave) * openLashFade;\n\n    float lashLWave = sin(tiltX * 22.0 + fbm(vec2(tiltX * 5.0, tiltY * 5.0 + 3.0)) * 4.2);\n    float lashLMask = step(lowerY - 0.02, tiltY) * step(tiltY, lowerY + 0.24) * insideX\n                    * smoothstep(0.40 + (tiltY - lowerY) * 2.1, 0.65 + (tiltY - lowerY) * 2.1, lashLWave) * openLashFade;\n\n    float lidRim = (smoothstep(0.048, 0.016, abs(tiltY - upperY)) + smoothstep(0.034, 0.012, abs(tiltY - lowerY))) * insideX;\n    float inkBlack = clamp(lashUMask + lashLMask + lidRim + closedSeam * 0.96, 0.0, 1.0);\n\n    // Composite eyeball STRICTLY inside open eyelids!\n    vec3 outCol = mix(skinCol, eyeCol, insideLids);\n    outCol = mix(outCol, vec3(0.004, 0.002, 0.008), inkBlack * 0.96);\n\n    // --- 4. SHATTERED JAGGED POLYGONAL CAVITY PORTAL (STRICTLY INSIDE OPEN EYELIDS!) ---\n    float polyD = sdJaggedGlassHole(dpBase / max(0.001, mix(0.001, 1.16, u_shattered)));\n    float portalSolid = (u_shattered < 0.01) ? 1.0 : smoothstep(-0.004, 0.005, polyD);\n    portalSolid = mix(1.0, portalSolid, insideLids);\n    if (u_shutter_mode > 0.5) {\n        portalSolid = 1.0 - insideLids;\n    }\n\n    float holeRim = (u_shattered < 0.01) ? 0.0 : smoothstep(0.014, 0.002, abs(polyD)) * insideLids * u_shattered;\n    outCol += vec3(1.38, 0.94, 1.15) * holeRim * 0.85;\n\n    // Gentle vertical vignette so upper forehead & lower cheek fade organically into pure OLED black\n    float frameVig = smoothstep(2.45, 1.15, abs(ay));\n    outCol *= frameVig;\n\n    fragColor = vec4(outCol, portalSolid);\n}\n"



MASTER_PORTAL_VS = '\n#version 330 core\nin vec3 in_pos;\nin vec2 in_uv;\nout vec2 v_uv;\nout float v_depth;\nuniform mat4 u_mvp;\nuniform float u_z_offset;\nuniform float u_dome_curve; // 0.0 = exact 100% full-frame edge-to-edge (ZERO border leak!), 1.0 = full 3D eyeball dome!\nvoid main() {\n    v_uv = in_uv;\n    vec3 p = vec3(in_pos.x, in_pos.y, in_pos.z * u_dome_curve + u_z_offset);\n    gl_Position = u_mvp * vec4(p, 1.0);\n    v_depth = gl_Position.w;\n}\n'



LOOP_PORTAL_FS = '\n#version 330 core\nin vec2 v_uv;\nin float v_depth;\nout vec4 fragColor;\n\nuniform sampler2D u_ascii_tex;\nuniform float u_plane_alpha;\nuniform float u_shattered;\nuniform float u_end_oval_mask;  // 0.0 = full solid OLED frame; 1.0 = organic feathered oval dissolve (ZERO black box!)\n\nvoid main() {\n    vec4 tex = texture(u_ascii_tex, v_uv);\n\n    vec2 px = vec2(1.0 / 1080.0, 1.0 / 1920.0);\n    float aNear = (\n        texture(u_ascii_tex, v_uv + vec2( px.x * 7.0, 0.0)).a +\n        texture(u_ascii_tex, v_uv + vec2(-px.x * 7.0, 0.0)).a +\n        texture(u_ascii_tex, v_uv + vec2(0.0,  px.y * 7.0)).a +\n        texture(u_ascii_tex, v_uv + vec2(0.0, -px.y * 7.0)).a\n    ) * 0.25;\n    float aFar = (\n        texture(u_ascii_tex, v_uv + vec2( px.x * 18.0,  px.y * 18.0)).a +\n        texture(u_ascii_tex, v_uv + vec2(-px.x * 18.0,  px.y * 18.0)).a +\n        texture(u_ascii_tex, v_uv + vec2( px.x * 18.0, -px.y * 18.0)).a +\n        texture(u_ascii_tex, v_uv + vec2(-px.x * 18.0, -px.y * 18.0)).a\n    ) * 0.25;\n    float aAvg = aNear * 0.55 + aFar * 0.45;\n\n    float innerShadow = (1.0 - tex.a) * smoothstep(0.02, 0.65, aAvg) * u_shattered;\n    float edgeSoft = smoothstep(0.18, 0.96, tex.a * aNear + tex.a * 0.45);\n    float nearFade = smoothstep(0.18, 0.95, v_depth);\n\n    float isRim = smoothstep(0.10, 0.88, tex.a) * smoothstep(0.98, 0.22, aAvg) * u_shattered;\n    vec3 col = tex.rgb;\n    col = mix(col, col * vec3(0.32, 0.20, 0.52), isRim * 0.82);\n\n    float outAlpha = max(edgeSoft, innerShadow * 0.78) * u_plane_alpha * nearFade;\n\n    // When the End Eye emerges in the distance at the end of the canyon, dissolve its rectangular black borders\n    // smoothly into pure transparency so ONLY the glowing ASCII Eye itself materializes out of the 3D void!\n    if (u_end_oval_mask > 0.005) {\n        vec2 c = (v_uv - 0.5) * vec2(2.15, 3.65);\n        float oval = smoothstep(1.18, 0.42, length(c));\n        float lum = max(max(col.r, col.g), col.b);\n        float glyphVis = smoothstep(0.025, 0.14, lum);\n        float organicMask = clamp(oval * (0.28 + 0.72 * glyphVis) + glyphVis * oval * 0.5, 0.0, 1.0);\n        outAlpha *= mix(1.0, organicMask, u_end_oval_mask);\n    }\n\n    if (outAlpha < 0.01) discard;\n    vec3 outCol = mix(vec3(0.006, 0.002, 0.016), col, edgeSoft / max(edgeSoft + innerShadow * 0.78, 1e-4));\n    fragColor = vec4(outCol, outAlpha);\n}\n'



SHARD_VS = '\n#version 330 core\nin vec3 in_local;\nin vec3 in_normal;\nin vec2 in_uv;\nin vec3 in_center;\nin vec3 in_vel;\nin vec3 in_rot_axis;\nin vec4 in_meta;\n\nout vec2 v_uv;\nout vec3 v_nrm;\nout vec3 v_wpos;\nout float v_edge;\nout float v_depth;\n\nuniform mat4 u_mvp;\nuniform float u_shatter_t;\n\nmat3 axisAngleMat(vec3 axis, float a) {\n    float c = cos(a), s = sin(a), oc = 1.0 - c;\n    return mat3(\n        oc * axis.x * axis.x + c,          oc * axis.x * axis.y - axis.z * s, oc * axis.z * axis.x + axis.y * s,\n        oc * axis.x * axis.y + axis.z * s, oc * axis.y * axis.y + c,          oc * axis.y * axis.z - axis.x * s,\n        oc * axis.z * axis.x - axis.y * s, oc * axis.y * axis.z + axis.x * s, oc * axis.z * axis.z + c\n    );\n}\n\nvoid main() {\n    float dt = max(0.0, u_shatter_t - in_meta.y);\n    float burstDisp = (1.0 - exp(-3.4 * dt)) / 3.4 + 0.080 * dt;\n    float rotAng = in_meta.x * ((1.0 - exp(-2.6 * dt)) / 2.6 + 0.14 * dt);\n\n    mat3 R = axisAngleMat(normalize(in_rot_axis), rotAng);\n    vec3 pRot = R * in_local;\n    vec3 nRot = R * in_normal;\n    float floatBob = sin(u_shatter_t * 1.8 + in_meta.w * 25.0) * 0.040 * smoothstep(0.25, 1.2, dt);\n    vec3 wpos = in_center + in_vel * burstDisp * 0.72 + vec3(0.0, floatBob, 0.0) + pRot;\n\n    v_uv = in_uv;\n    v_nrm = normalize(nRot);\n    v_wpos = wpos;\n    v_edge = in_meta.z;\n    gl_Position = u_mvp * vec4(wpos, 1.0);\n    v_depth = gl_Position.w;\n}\n'



BURST_PT_FS = '\n#version 330 core\nin vec3 v_col;\nin float v_alpha;\nout vec4 fragColor;\nvoid main() {\n    vec2 c = gl_PointCoord - 0.5;\n    float d = length(c) * 2.0;\n    if (d > 1.0) discard;\n    fragColor = vec4(v_col, exp(-d * d * 4.0) * v_alpha);\n}\n'



FLOOR_VS = '\n#version 330 core\nin vec2 in_xz;  // local grid [-1, 1] x [0, 1]\nout vec3 v_wpos;\nout float v_depth;\nuniform mat4 u_mvp;\nuniform float u_cam_z;\nuniform float u_floor_y;\nvoid main() {\n    float wx = in_xz.x * 48.0;\n    float wz = u_cam_z + 2.0 - in_xz.y * 58.0;\n    vec3 wpos = vec3(wx, u_floor_y, wz);\n    v_wpos = wpos;\n    vec4 clip = u_mvp * vec4(wpos, 1.0);\n    gl_Position = clip;\n    v_depth = clip.w;\n}\n'



SPEED_VS = '\n#version 330 core\nin vec3 in_pos;\nin vec3 in_col;\nin vec2 in_meta; // [is_head (1=front, 0=tail), phase]\n\nout vec3 v_col;\nout float v_alpha;\n\nuniform mat4 u_mvp;\nuniform float u_tile_z;\nuniform float u_speed_vis;\nuniform float u_sub;\n\nvoid main() {\n    vec3 p = in_pos;\n    p.z += u_tile_z;\n    // Stretch slightly longer on sub-bass surges\n    if (in_meta.x < 0.5) {\n        p.z += 0.35 * u_sub;\n    }\n    vec4 clip = u_mvp * vec4(p, 1.0);\n    gl_Position = clip;\n\n    float dist = max(clip.w, 0.15);\n    // Only visible when gliding near the camera periphery (clean center!)\n    vec2 ndc = clip.xy / max(clip.w, 0.001);\n    float periph = smoothstep(0.32, 1.05, length(ndc));\n    float nearFade = smoothstep(0.25, 1.40, dist);\n    float farFade = smoothstep(18.0, 4.0, dist);\n\n    v_col = in_col * (0.95 + 0.25 * u_sub);\n    // Bright crisp streak head, feathery fading tail!\n    v_alpha = (0.12 + 0.88 * in_meta.x) * 0.28 * periph * nearFade * farFade * u_speed_vis;\n}\n'



SPEED_FS = '\n#version 330 core\nin vec3 v_col;\nin float v_alpha;\nout vec4 fragColor;\nvoid main() {\n    if (v_alpha <= 0.002) discard;\n    fragColor = vec4(v_col, v_alpha);\n}\n'



VEIL_FS = '\n#version 330 core\nin vec3 v_col;\nin float v_alpha;\nout vec4 fragColor;\nvoid main() {\n    if (v_alpha <= 0.002) discard;\n    fragColor = vec4(v_col, v_alpha);\n}\n'



UNIFIED_VEIL_VS = '\n#version 330 core\nin vec3 in_pos;\nin vec3 in_col;\nin vec4 in_meta;\n\nout vec3 v_col;\nout float v_alpha;\n\nuniform mat4 u_mvp;\nuniform float u_tile_z;\nuniform float u_time;\nuniform float u_sub;\nuniform float u_world_vis;\n\nvoid main() {\n    float tk = in_meta.x;\n    float ph = in_meta.z;\n    float fade = in_meta.w;\n\n    vec3 p = in_pos;\n    p.z += u_tile_z;\n    float wave = sin(tk * 5.0 - u_time * 1.6 + ph * 14.0) * 0.14 * sin(tk * 3.14159);\n    p.x += wave;\n    p.y += cos(tk * 4.0 - u_time * 1.2 + ph * 9.0) * 0.08 * sin(tk * 3.14159);\n\n    vec4 clip = u_mvp * vec4(p, 1.0);\n    gl_Position = clip;\n\n    float dist = max(clip.w, 0.15);\n    float nearFade = smoothstep(0.80, 3.20, dist);\n    float farFade = smoothstep(46.0, 12.0, dist);\n\n    float pulse = 0.85 + 0.25 * sin(tk * 12.0 - u_time * 3.5 + ph * 20.0);\n    float colLum = clamp(dot(in_col, vec3(0.30, 0.45, 0.25)), 0.55, 1.35);\n    // Unified soft lavender-silver mist matching the Eye!\n    v_col = mix(vec3(0.55, 0.36, 0.92), vec3(0.92, 0.88, 1.05), tk) * colLum * pulse * (0.90 + 0.22 * u_sub);\n    v_alpha = fade * 0.068 * nearFade * farFade * u_world_vis;\n}\n'



BLUR_FS = '\n#version 330 core\nin vec2 v_uv;\nout vec4 fragColor;\nuniform sampler2D u_tex;\nuniform vec2 u_dir;\nvoid main() {\n    float weights[5] = float[5](0.227027, 0.1945946, 0.1216216, 0.054054, 0.016216);\n    vec3 acc = texture(u_tex, v_uv).rgb * weights[0];\n    for (int i = 1; i < 5; i++) {\n        vec2 off = u_dir * float(i) * 1.65;\n        acc += texture(u_tex, v_uv + off).rgb * weights[i];\n        acc += texture(u_tex, v_uv - off).rgb * weights[i];\n    }\n    fragColor = vec4(acc, 1.0);\n}\n'
