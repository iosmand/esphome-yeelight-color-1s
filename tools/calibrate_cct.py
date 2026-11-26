#!/usr/bin/env python3
"""Planckian CIE 1931 CCT Calibration Helper for ESP32 RGBW Bulbs (Yeelight Color 1S).

Computes the empirical White-to-RGB luminous efficacy constants (K_warm, K_cool)
and full 1700K-6500K non-overlapping duty ratios from smartphone CCT meter
measurements (e.g., iPhone "White Balance Kelvin Meter CCT" aimed at a matte
white A4 sheet illuminated solely by the bulb).

Zero external dependencies (Python 3 stdlib only).

Example (reproducing the reference Yeelight Color 1S YLDP13YL calibration):
    python3 tools/calibrate_cct.py
    python3 tools/calibrate_cct.py --native-xy 0.361 0.363 --native-k 4500 \
        --warm-dw 0.178 --warm-xy 0.411 0.398 \
        --cool-dw 0.701 --cool-xy 0.347 0.342
"""

import argparse


def planck_xy(kelvin: float) -> tuple[float, float]:
    """Approximate CIE 1931 (x, y) on the Planckian locus (Kang et al. 2002)."""
    t = float(kelvin)
    if t <= 4000.0:
        x = (
            -0.2661239e9 / (t**3)
            - 0.2343589e6 / (t**2)
            + 0.8776956e3 / t
            + 0.179910
        )
    else:
        x = (
            -3.0258469e9 / (t**3)
            + 2.1070379e6 / (t**2)
            + 0.2226347e3 / t
            + 0.240390
        )
    if t <= 2222.0:
        y = -1.1063814 * (x**3) - 1.34811020 * (x**2) + 2.18555832 * x - 0.20219683
    elif t <= 4000.0:
        y = -0.9549476 * (x**3) - 1.37418593 * (x**2) + 2.09137015 * x - 0.16748867
    else:
        y = 3.0817580 * (x**3) - 5.87338670 * (x**2) + 3.75112997 * x - 0.37001483
    return x, y


def solve_k(d_white: float, x_measured: float, x_white: float, x_end: float) -> float:
    """Solve relative White-to-RGB XYZ strength K from a single mixed hpoint sample.

    Given light fraction a = (x_meas - x_w) / (x_end - x_w) and duty d_rgb = 1 - d_w:
        a = d_rgb / (d_rgb + K * d_w)  =>  K = (d_rgb / d_w) * (1 - a) / a
    """
    a = (x_measured - x_white) / (x_end - x_white)
    if not (0.0 < a < 1.0):
        raise ValueError(
            f"Measured x={x_measured:.4f} must lie strictly between x_white={x_white:.4f} and x_end={x_end:.4f}."
        )
    d_rgb = 1.0 - d_white
    return (d_rgb / d_white) * ((1.0 - a) / a)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compute K_warm / K_cool CIE 1931 calibration constants for ESPHome RGBW bulbs."
    )
    parser.add_argument("--native-k", type=float, default=4500.0, help="Measured native White LED Kelvin (default: 4500)")
    parser.add_argument("--native-xy", type=float, nargs=2, default=[0.361, 0.363], metavar=("X", "Y"), help="Measured native White LED CIE xy")
    parser.add_argument("--warm-dw", type=float, default=0.178, help="White duty fraction used during warm test sample (0..1)")
    parser.add_argument("--warm-xy", type=float, nargs=2, default=[0.411, 0.398], metavar=("X", "Y"), help="Measured CIE xy of warm test sample")
    parser.add_argument("--cool-dw", type=float, default=0.701, help="White duty fraction used during cool test sample (0..1)")
    parser.add_argument("--cool-xy", type=float, nargs=2, default=[0.347, 0.342], metavar=("X", "Y"), help="Measured CIE xy of cool test sample")
    parser.add_argument("--x-amber", type=float, default=0.5609, help="Target CIE x of warm amber mix (1700K Planckian = 0.5609)")
    parser.add_argument("--x-cool", type=float, default=0.160, help="Effective CIE x of cool G+B LED mix (~0.160)")
    args = parser.parse_args()

    xw, yw = args.native_xy
    xw_planck, _ = planck_xy(args.native_k)
    k_warm = solve_k(args.warm_dw, args.warm_xy[0], xw, args.x_amber)
    k_cool = solve_k(args.cool_dw, args.cool_xy[0], xw, args.x_cool)

    print("=== Fitted Calibration Constants (paste into update_yeelight_hw) ===")
    print(f"  Native White LED : {args.native_k:.0f} K  (measured xy=({xw:.4f}, {yw:.4f}), Planckian X_W={xw_planck:.4f})")
    print(f"  K_warm           : {k_warm:.2f}x  (White vs R+G amber)")
    print(f"  K_cool           : {k_cool:.2f}x  (White vs G+B cool)")
    print()
    print("=== Predicted Non-Overlapping Duty Table (sum = 1.000) ===")
    print(f"{'Kelvin':>7} {'Mired':>6} {'Target xy':>18} {'d_W':>7} {'d_R':>7} {'d_G':>7} {'d_B':>7}")
    for kelvin in [1700, 2000, 2400, 2700, 3000, 3500, 4000, int(args.native_k), 5000, 5500, 6000, 6500]:
        tx, ty = planck_xy(kelvin)
        if kelvin < args.native_k:
            a = max(0.0, min(1.0, (tx - xw_planck) / (args.x_amber - xw_planck)))
            d_amb = (k_warm * a) / (1.0 + (k_warm - 1.0) * a)
            d_amb_eff = 0.985 * d_amb
            d_w = 1.0 - d_amb_eff
            g_frac = 0.34 + 0.03 * (4.0 * a * (1.0 - a))
            d_r = d_amb_eff * (1.0 - g_frac)
            d_g = d_amb_eff * g_frac
            d_b = 0.0
        else:
            a = max(0.0, min(0.35, (xw_planck - tx) / (xw_planck - args.x_cool)))
            d_cool = (k_cool * a) / (1.0 + (k_cool - 1.0) * a)
            d_w = 1.0 - d_cool
            d_r = 0.0
            d_g = d_cool * 0.51
            d_b = d_cool * 0.49
        print(f"{kelvin:6d}K {1e6/kelvin:6.1f}  ({tx:.4f}, {ty:.4f}) {d_w:7.3f} {d_r:7.3f} {d_g:7.3f} {d_b:7.3f}")


if __name__ == "__main__":
    main()
