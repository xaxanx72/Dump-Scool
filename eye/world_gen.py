"""
ethereal_world.py — v3 God-Tier 620,000-Point Ethereal Fractal Citadel World Generator
Directly engineered to rival the breathtaking architectural scale & palette of the reference:
  - Sleek low mirror-ash horizon floor (FLOOR_Y = -3.40, camera skimming low & fast -> bottom ~15% of screen!)
  - 340,000 ultra-luminous pearl-white & mother-of-pearl opal points forming colossal asymmetric
    Fractal Gothic Cathedrals, sweeping terraced megastructures, overhead sky-bridges & horizon cities
  - 210,000 luminous points forming the BOLD INVERTED FLOATING SKY-CITY CANOPY (y = 2.6..6.8)
    filling the upper 30% of the screen + 70,000 razor-thin vertical silver-white rain curtains
    falling through deep pitch-black abyss!
  - 70,000 points forming glowing shoreline miniature needle-cities & terraced misty mountain bases
  - 3,400 luminous silky sweeping pearl-mist river currents curving from the horizon plain up into the cathedrals
  - 5,500 crisp subtle peripheral 3D velocity speed-streaks for continuous non-stop flight sensation
"""

from __future__ import annotations

import math
import os
import numpy as np

LOOP_Z = 34.0
FLOOR_Y = -3.40


def _pearl_opal_color(rng: np.random.Generator, n: int, opal_strength: np.ndarray, brightness: np.ndarray) -> np.ndarray:
    """
    Luminous pearl-white / frost-ivory base + ethereal mother-of-pearl iridescent shimmer
    (lush pastel rose-pink, ice-cyan, champagne-gold, soft lavender) inside the brightest spire cores & sky canopy!
    """
    base = np.array([0.95, 0.94, 0.97], dtype=np.float32)[None, :] * rng.uniform(0.86, 1.08, size=(n, 1)).astype(np.float32)
    opal_pal = np.array(
        [
            [1.00, 0.48, 0.76],  # luminous rose-pink mother-of-pearl (signature ref spire glow!)
            [0.52, 0.92, 1.00],  # ethereal ice-cyan opal
            [1.00, 0.80, 0.48],  # warm champagne-gold glint
            [0.82, 0.64, 1.00],  # pale prism-lavender
            [1.00, 0.99, 1.00],  # pure radiant white
        ],
        dtype=np.float32,
    )
    oid = rng.integers(0, len(opal_pal), size=n)
    opal = opal_pal[oid]
    w = np.clip(opal_strength, 0.0, 0.95)[:, None]
    col = (base * (1.0 - w) + opal * w) * brightness[:, None]
    return np.clip(col, 0.0, 1.65).astype(np.float32)


def _sample_gothic_tower(
    rng: np.random.Generator,
    cx: float,
    cz: float,
    base_y: float,
    height: float,
    base_w: float,
    n_pts: int,
    opal_amt: float = 0.35,
    lean_x: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Hyper-detailed solid-reading stepped Fractal Gothic Cathedral Spire."""
    u = rng.uniform(0.0, 1.0, size=n_pts).astype(np.float32)
    is_ledge = rng.random(n_pts) < 0.24
    ledge_tiers = rng.choice([0.12, 0.25, 0.39, 0.54, 0.69, 0.82, 0.91], size=n_pts).astype(np.float32)
    h_t = np.where(is_ledge, ledge_tiers + rng.normal(0.0, 0.008, size=n_pts), u ** 1.08).astype(np.float32)
    h_t = np.clip(h_t, 0.0, 1.0)

    tier_idx = np.floor(h_t * 7.0) / 7.0
    step_profile = (1.0 - tier_idx * 0.72) * ((1.0 - h_t) ** 0.65)
    crown = np.where(h_t > 0.84, ((1.0 - h_t) / 0.16) ** 0.62, 1.0)
    local_w = base_w * np.maximum(0.035, step_profile * crown)

    ang = rng.uniform(0.0, 2.0 * math.pi, size=n_pts).astype(np.float32)
    ca, sa = np.cos(ang), np.sin(ang)
    sq_norm = 1.0 / np.maximum(np.maximum(np.abs(ca), np.abs(sa)), 0.72)
    buttress = 0.85 + 0.15 * np.abs(np.cos(ang * 4.0))
    rad_f = np.where(
        is_ledge,
        rng.uniform(0.28, 1.04, size=n_pts),
        np.where(rng.random(n_pts) < 0.78, rng.uniform(0.84, 1.02, size=n_pts), rng.uniform(0.12, 0.84, size=n_pts)),
    ).astype(np.float32)

    x = cx + ca * sq_norm * buttress * local_w * rad_f + lean_x * (h_t ** 2.1) + rng.normal(0.0, 0.016, size=n_pts).astype(np.float32)
    y = base_y + h_t * height
    z = cz + sa * sq_norm * buttress * local_w * rad_f + rng.normal(0.0, 0.016, size=n_pts).astype(np.float32)
    pts = np.stack([x, y, z], axis=-1).astype(np.float32)

    facing = 0.64 + 0.36 * np.clip(ca * 0.62 + sa * 0.78, -0.4, 1.0)
    ledge_boost = np.where(is_ledge, 0.36, 0.0)
    h_glow = 0.62 + 0.68 * (h_t ** 0.65)
    bright = np.clip(h_glow * facing + ledge_boost, 0.38, 1.55).astype(np.float32)

    # Luminous rose-pink / cyan / champagne opal glow inside upper spire core (just like Ref!)
    core_prox = np.clip(1.15 - rad_f, 0.0, 1.0)
    opal_w = opal_amt * (0.45 + 0.55 * np.clip((h_t - 0.12) / 0.88, 0.0, 1.0)) * (0.45 + 0.55 * core_prox)
    col = _pearl_opal_color(rng, n_pts, opal_w, bright)
    sz = rng.uniform(0.95, 1.85, size=n_pts).astype(np.float32) * np.where(is_ledge, 1.18, 1.0)
    return pts, col, sz


def generate_ethereal_world(cache_path: str | None = None, seed: int = 2026) -> dict[str, np.ndarray]:
    if cache_path and os.path.exists(cache_path):
        data = np.load(cache_path)
        return {k: data[k] for k in data.files}

    rng = np.random.default_rng(seed)
    pt_pos, pt_col, pt_meta = [], [], []

    def add_pts(pos, col, sz, kind, refl=1.0):
        n = len(pos)
        phase = rng.uniform(0.0, 1.0, size=n).astype(np.float32)
        meta = np.stack(
            [
                np.full(n, float(kind), dtype=np.float32),
                sz.astype(np.float32),
                phase,
                np.full(n, float(refl), dtype=np.float32),
            ],
            axis=-1,
        )
        pt_pos.append(pos.astype(np.float32))
        pt_col.append(col.astype(np.float32))
        pt_meta.append(meta.astype(np.float32))

    # -----------------------------------------------------------------------
    # 1. 18 ASYMMETRIC COLOSSAL FRACTAL GOTHIC CITADELS & SKY-ARCHES (345,000 pts!)
    # Monumental pearl-white cathedrals with glowing rose/cyan/gold opal hearts rising into the canopy!
    # -----------------------------------------------------------------------
    n_citadels = 18
    z_positions = (np.linspace(1.2, LOOP_Z - 1.2, n_citadels) + rng.uniform(-0.5, 0.5, size=n_citadels)) % LOOP_Z
    hero_anchors = []

    for idx in range(n_citadels):
        cz = float(z_positions[idx])
        # Asymmetric visual drama: bias gigantic towering cathedrals heavily on right/left alternately
        # while leaving dramatic pitch-black negative sky contrast on the opposite upper quadrant!
        side = 1.0 if (idx % 3 != 1) else -1.0
        is_hero = (idx % 2 == 0)

        cx = side * float(rng.uniform(2.5, 4.0) if is_hero else rng.uniform(4.2, 7.0))
        main_h = float(rng.uniform(8.2, 11.2) if is_hero else rng.uniform(4.5, 7.6))
        main_w = float(rng.uniform(1.65, 2.45) if is_hero else rng.uniform(1.15, 1.85))
        lean = -side * float(rng.uniform(0.35, 1.25) if is_hero else rng.uniform(0.10, 0.45))

        if is_hero:
            hero_anchors.append((cx, cz, main_h, main_w, side, lean))

        # Colossal main Gothic spire (10,500 dense points on heroes!)
        p_m, c_m, s_m = _sample_gothic_tower(
            rng, cx, cz, FLOOR_Y, main_h, main_w,
            n_pts=10_500 if is_hero else 5_200,
            opal_amt=0.78 if is_hero else 0.34,
            lean_x=lean,
        )
        add_pts(p_m, c_m, s_m, kind=0, refl=1.0)

        # Clustered Gothic buttresses, spires & terraced white castle flanks
        n_subs = 20 if is_hero else 12
        for s_i in range(n_subs):
            ang = rng.uniform(0.0, 2.0 * math.pi)
            dist = rng.uniform(0.35, 2.35) * main_w
            sx = cx + math.cos(ang) * dist
            if abs(sx) < 1.85:
                sx = math.copysign(1.85 + rng.uniform(0.05, 0.70), side)
            sz_c = (cz + math.sin(ang) * dist) % LOOP_Z
            sh = main_h * float(rng.uniform(0.18, 0.72) ** 1.02)
            sw = main_w * float(rng.uniform(0.18, 0.48))
            p_s, c_s, s_s = _sample_gothic_tower(
                rng, sx, sz_c, FLOOR_Y, sh, sw,
                n_pts=820 if is_hero else 480,
                opal_amt=0.58 if (is_hero and s_i < 6) else 0.22,
                lean_x=lean * 0.42,
            )
            add_pts(p_s, c_s, s_s, kind=0, refl=1.0)

    # 3 Sweeping High Gothic Light-Bridges / Arches spanning overhead across the canyon (y = 1.6..4.2 -> camera flies cleanly UNDER them!)
    for b_i in range(3):
        bz = (5.5 + b_i * (LOOP_Z / 3.0)) % LOOP_Z
        n_br = 6_500
        u = rng.uniform(-1.0, 1.0, size=n_br).astype(np.float32)
        bx = u * 5.2
        # Pointed Gothic arch curving gracefully overhead above flight altitude!
        by = 2.6 + 1.55 * (1.0 - np.abs(u) ** 1.35) + rng.normal(0.0, 0.16, size=n_br).astype(np.float32)
        b_z = bz + rng.normal(0.0, 0.32, size=n_br).astype(np.float32)
        bpos = np.stack([bx, by, b_z], axis=-1).astype(np.float32)
        bbright = np.clip(0.85 + 0.50 * (1.0 - np.abs(u)), 0.45, 1.45).astype(np.float32)
        bcol = _pearl_opal_color(rng, n_br, 0.48 * (1.0 - np.abs(u)), bbright)
        add_pts(bpos, bcol, rng.uniform(0.95, 1.90, size=n_br), kind=0, refl=0.0)

    # -----------------------------------------------------------------------
    # 2. GLEAMING HORIZON SHORELINE NEEDLE-CITIES & LUMINOUS FOOTHILLS (72,000 pts!)
    # Including tiny gleaming white spire-beacons standing far down the horizon aisle!
    # -----------------------------------------------------------------------
    for i_h in range(135):
        side = 1.0 if rng.random() < 0.5 else -1.0
        # Keep immediate flight lane clear, pack gleaming skyline clusters from |x|=1.7 out to 14!
        hx = side * float(rng.uniform(1.75, 13.5))
        hz = float(rng.uniform(0.0, LOOP_Z))
        hh = float(rng.uniform(0.55, 2.85))
        hw = float(rng.uniform(0.16, 0.58))
        p_h, c_h, s_h = _sample_gothic_tower(rng, hx, hz, FLOOR_Y, hh, hw, 380, opal_amt=0.28)
        c_h = np.clip(c_h * 1.25, 0.0, 1.55)
        add_pts(p_h, c_h, s_h, kind=0, refl=1.0)

    # Luminous white misty terraced foothills sweeping seamlessly from mirror floor into the cathedrals (20,700 pts)
    n_foot = 20_700
    fside = rng.choice([-1.0, 1.0], size=n_foot).astype(np.float32)
    fx = fside * (1.55 + (rng.uniform(0.0, 1.0, size=n_foot) ** 1.1) * 11.5).astype(np.float32)
    fz = rng.uniform(0.0, LOOP_Z, size=n_foot).astype(np.float32)
    r_env = np.clip((np.abs(fx) - 1.5) / 3.4, 0.0, 1.0)
    r_h = (0.55 + 1.45 * np.sin(fz * 0.52 + fx * 0.30) ** 2) * r_env
    fy = FLOOR_Y + (rng.uniform(0.0, 1.0, size=n_foot).astype(np.float32) ** 1.5) * r_h
    fpos = np.stack([fx, fy, fz], axis=-1)
    fbright = np.clip(0.75 + 0.65 * (fy - FLOOR_Y) / 1.5, 0.48, 1.38).astype(np.float32)
    fcol = _pearl_opal_color(rng, n_foot, np.full(n_foot, 0.14, dtype=np.float32), fbright)
    add_pts(fpos, fcol, rng.uniform(1.0, 2.0, size=n_foot), kind=0, refl=0.0)

    # -----------------------------------------------------------------------
    # 3. BOLD LUMINOUS INVERTED FLOATING SKY-CITY CANOPY & VERTICAL SILVER RAIN (210,000 pts!)
    # Positioned squarely in the TOP 30% of camera view (y = +2.8 .. +6.8) -> unmistakable
    # hanging cloud-citadel canopy dripping razor-thin vertical silver-opal threads into black sky!
    # -----------------------------------------------------------------------
    n_canopy = 135_000
    cx_can = rng.normal(0.0, 5.4, size=n_canopy).astype(np.float32)
    cx_can = np.clip(cx_can, -13.5, 13.5)
    cz_can = rng.uniform(0.0, LOOP_Z, size=n_canopy).astype(np.float32)

    # Sculpted hanging inverted cloud-megastructure strata (asymmetric denser clusters on right/top like Ref!)
    undul = 0.85 * np.sin(cx_can * 0.45 + cz_can * 0.36) + 0.58 * np.cos(cz_can * 0.70 - cx_can * 0.40)
    strata = np.floor(rng.uniform(0.0, 6.0, size=n_canopy)).astype(np.float32) * 0.38
    cy_can = 3.10 + 0.55 * np.exp(-(cx_can / 3.4) ** 2) + undul + strata + rng.normal(0.0, 0.12, size=n_canopy).astype(np.float32)
    cpos = np.stack([cx_can, cy_can, cz_can], axis=-1).astype(np.float32)

    # Radiant pearl-white & mother-of-pearl iridescent cloud-city canopy!
    clump = 0.55 + 0.45 * np.sin(cx_can * 0.85 + cz_can * 0.55) * np.cos(cz_can * 0.42 - 0.5)
    c_bright = np.clip(0.65 + 0.85 * np.exp(-((cy_can - 4.1) / 1.45) ** 2) * clump, 0.32, 1.50).astype(np.float32)
    c_opal = 0.58 * np.clip((c_bright - 0.58) / 0.80, 0.0, 1.0)
    ccol = _pearl_opal_color(rng, n_canopy, c_opal, c_bright)
    add_pts(cpos, ccol, rng.uniform(1.05, 2.35, size=n_canopy), kind=1, refl=0.0)

    # 75,000 Razor-Thin Vertical Silver-Opal Rain Curtains dripping straight down from canopy into dark sky!
    n_curt = 750
    per_curt = 100
    rx_c = rng.uniform(-11.5, 11.5, size=n_curt).astype(np.float32)
    rx_c = np.where(np.abs(rx_c) < 1.35, np.sign(rx_c + 0.01) * (1.45 + rng.uniform(0.0, 3.0, size=n_curt)), rx_c)
    rz_c = rng.uniform(0.0, LOOP_Z, size=n_curt).astype(np.float32)
    r_top = rng.uniform(3.4, 6.4, size=n_curt).astype(np.float32)
    r_len = rng.uniform(3.0, 7.6, size=n_curt).astype(np.float32)
    r_opal = rng.uniform(0.05, 0.52, size=n_curt).astype(np.float32)

    td = rng.uniform(0.0, 1.0, size=(n_curt, per_curt)).astype(np.float32)
    dx_c = rx_c[:, None] + rng.normal(0.0, 0.014, size=(n_curt, per_curt)).astype(np.float32)
    dy_c = r_top[:, None] - td * r_len[:, None]
    dz_c = rz_c[:, None] + rng.normal(0.0, 0.014, size=(n_curt, per_curt)).astype(np.float32)
    dpos = np.stack([dx_c.ravel(), dy_c.ravel(), dz_c.ravel()], axis=-1)
    dfade = ((1.0 - td) ** 1.18 * rng.uniform(0.62, 1.12, size=(n_curt, per_curt))).ravel().astype(np.float32)
    dcol = _pearl_opal_color(rng, len(dpos), np.repeat(r_opal, per_curt) * dfade, 0.35 + 1.05 * dfade)
    add_pts(dpos, dcol, rng.uniform(0.85, 1.60, size=len(dpos)), kind=2, refl=0.0)

    # -----------------------------------------------------------------------
    # 4. SILKY SWEEPING PEARL-MIST LIGHT RIVER CURRENTS (3,200 sweeping curves up cathedral slopes!)
    # -----------------------------------------------------------------------
    n_veils = 3_200
    n_segs = 36
    veil_verts = []
    per_hero = n_veils // max(len(hero_anchors), 1)

    for h_idx, (cx, cz, main_h, main_w, side, lean) in enumerate(hero_anchors):
        s_off = rng.uniform(-1.5, 1.5, size=per_hero).astype(np.float32)
        z_off = rng.uniform(-2.4, 2.4, size=per_hero).astype(np.float32)
        h_sc = rng.uniform(0.70, 1.08, size=per_hero).astype(np.float32)
        phases = rng.uniform(0.0, 1.0, size=per_hero).astype(np.float32)
        is_opal = (rng.random(per_hero) < 0.32).astype(np.float32) * rng.uniform(0.28, 0.65, size=per_hero).astype(np.float32)
        strand_col = _pearl_opal_color(rng, per_hero, is_opal, np.full(per_hero, 1.05, dtype=np.float32))

        t_vals = np.linspace(0.0, 1.0, n_segs + 1, dtype=np.float32)
        pts = np.zeros((per_hero, n_segs + 1, 3), dtype=np.float32)
        cols = np.zeros((per_hero, n_segs + 1, 3), dtype=np.float32)
        metas = np.zeros((per_hero, n_segs + 1, 4), dtype=np.float32)

        x0 = cx - side * (2.6 + rng.uniform(0.0, 2.8, size=per_hero)) + s_off * 0.45
        y0 = np.full(per_hero, FLOOR_Y + 0.10, dtype=np.float32) + rng.uniform(0.0, 0.40, size=per_hero).astype(np.float32)
        z0 = cz + z_off

        x1 = cx + lean * 0.90 + rng.normal(0.0, 0.38, size=per_hero).astype(np.float32)
        y1 = FLOOR_Y + main_h * h_sc * 0.98
        z1 = cz + rng.normal(0.0, 0.45, size=per_hero).astype(np.float32)

        for k, tk in enumerate(t_vals):
            u_x = float(tk) ** 0.80
            u_y = float(tk) ** 2.60
            sin_env = max(0.0, math.sin(float(tk) * math.pi))
            sway = np.sin(float(tk) * math.pi * 1.4 + phases * 6.28) * 0.16 * sin_env
            pts[:, k, 0] = x0 * (1.0 - u_x) + x1 * u_x + sway
            pts[:, k, 1] = y0 * (1.0 - u_y) + y1 * u_y
            pts[:, k, 2] = z0 + (z1 - z0) * float(tk) + sway * 0.4
            fade = (sin_env ** 0.90) * (0.58 + 0.42 * float(tk))
            cols[:, k, :] = strand_col
            metas[:, k, 0] = float(tk)
            metas[:, k, 1] = float(h_idx)
            metas[:, k, 2] = phases
            metas[:, k, 3] = fade

        p0 = np.concatenate([pts[:, :-1, :], cols[:, :-1, :], metas[:, :-1, :]], axis=-1)
        p1 = np.concatenate([pts[:, 1:, :], cols[:, 1:, :], metas[:, 1:, :]], axis=-1)
        veil_verts.append(np.stack([p0, p1], axis=2).reshape(-1, 10))

    veils_arr = np.concatenate(veil_verts, axis=0).astype(np.float32)

    # -----------------------------------------------------------------------
    # 5. 5,500 SUBTLE PERIPHERAL 3D VELOCITY SPEED-STREAKS ("легкий эффект скорости"!)
    # -----------------------------------------------------------------------
    n_speed = 5_500
    sp_ang = rng.uniform(0.0, 2.0 * math.pi, size=n_speed).astype(np.float32)
    sp_rad = rng.uniform(1.80, 6.2, size=n_speed).astype(np.float32)
    sp_x = np.cos(sp_ang) * sp_rad
    sp_y = np.sin(sp_ang) * sp_rad * 1.15 + 0.5
    sp_z = rng.uniform(0.0, LOOP_Z, size=n_speed).astype(np.float32)
    sp_len = rng.uniform(0.55, 1.85, size=n_speed).astype(np.float32)
    sp_col = _pearl_opal_color(rng, n_speed, rng.uniform(0.0, 0.25, size=n_speed).astype(np.float32), np.full(n_speed, 0.95, dtype=np.float32))
    sp_ph = rng.uniform(0.0, 1.0, size=n_speed).astype(np.float32)

    v_head = np.stack([sp_x, sp_y, sp_z, sp_col[:, 0], sp_col[:, 1], sp_col[:, 2], np.ones(n_speed), sp_ph], axis=-1)
    v_tail = np.stack([sp_x, sp_y, sp_z + sp_len, sp_col[:, 0], sp_col[:, 1], sp_col[:, 2], np.zeros(n_speed), sp_ph], axis=-1)
    speed_arr = np.stack([v_head, v_tail], axis=1).reshape(-1, 8).astype(np.float32)

    out = {
        "pt_pos": np.concatenate(pt_pos, axis=0).astype(np.float32),
        "pt_col": np.concatenate(pt_col, axis=0).astype(np.float32),
        "pt_meta": np.concatenate(pt_meta, axis=0).astype(np.float32),
        "veils": veils_arr,
        "speed": speed_arr,
    }
    if cache_path:
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        np.savez(cache_path, **out)
    return out


if __name__ == "__main__":
    import time
    t0 = time.time()
    d = generate_ethereal_world()
    print(f"Generated v3 ethereal world in {time.time() - t0:.2f}s:", {k: v.shape for k, v in d.items()})
