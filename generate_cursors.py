#!/usr/bin/env python3
"""
Cross+ Invert — Minimalist Cross (+) Inverted Windows Cursor Pack Generator.

Generates multi-resolution (32, 48, 64, 96, 128 px) 1bpp monochrome hardware-XOR
inverted Windows cursors (.cur) and high-framerate 60 FPS (JifRate=1, the native
Windows .ani maximum) animated cursors (.ani), plus Install.inf, a zero-UAC
PowerShell apply script, and visual preview contact sheets / GIFs.
"""

from __future__ import annotations

import argparse
import math
import struct
from pathlib import Path
from typing import Callable, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Pixel states for 1bpp Windows hardware cursor (AND / XOR truth table):
#   0 = Transparent  (AND=1, XOR=0)
#   1 = Inverted     (AND=1, XOR=1) -> ~ScreenColor
#   2 = Opaque Black (AND=0, XOR=0)
#   3 = Opaque White (AND=0, XOR=1)
TRANS = 0
INVERT = 1
BLACK = 2
WHITE = 3

SIZES = (128, 96, 64, 48, 32)


# ---------------------------------------------------------------------------
# Vectorized Binary Encoders: 1bpp DIB, .CUR, .ANI
# ---------------------------------------------------------------------------

def encode_1bpp_dib(grid: np.ndarray) -> bytes:
    """Encode an HxW uint8 array of {TRANS, INVERT, BLACK, WHITE} as 1bpp DIB."""
    h, w = grid.shape
    row_bytes = ((w + 31) // 32) * 4

    # Bottom-up row order for BMP
    g = grid[::-1]
    xor_bits = (g == INVERT) | (g == WHITE)
    and_bits = (g == TRANS) | (g == INVERT)

    xor_packed = np.packbits(xor_bits, axis=1, bitorder="big")
    and_packed = np.packbits(and_bits, axis=1, bitorder="big")

    pad_cols = row_bytes - xor_packed.shape[1]
    if pad_cols > 0:
        pad = np.zeros((h, pad_cols), dtype=np.uint8)
        xor_packed = np.hstack([xor_packed, pad])
        and_packed = np.hstack([and_packed, pad])

    xor_bytes = xor_packed.tobytes()
    and_bytes = and_packed.tobytes()
    img_size = len(xor_bytes) + len(and_bytes)

    header = struct.pack(
        "<IiiHHIIiiII",
        40,         # biSize
        w,          # biWidth
        h * 2,      # biHeight (XOR + AND)
        1,          # biPlanes
        1,          # biBitCount
        0,          # biCompression = BI_RGB
        img_size,   # biSizeImage
        0, 0,       # XPelsPerMeter, YPelsPerMeter
        0, 0,       # ClrUsed, ClrImportant
    )
    palette = struct.pack("<BBBBBBBB", 0, 0, 0, 0, 255, 255, 255, 0)
    return header + palette + xor_bytes + and_bytes


def encode_cur(entries: Sequence[tuple[np.ndarray, tuple[int, int]]]) -> bytes:
    """Encode multiple (grid, (hx, hy)) resolutions into a single .cur file."""
    dibs = [encode_1bpp_dib(grid) for grid, _ in entries]
    count = len(entries)
    out = bytearray()
    out.extend(struct.pack("<HHH", 0, 2, count))

    offset = 6 + count * 16
    for (grid, (hx, hy)), dib in zip(entries, dibs):
        h, w = grid.shape
        bw = w if w < 256 else 0
        bh = h if h < 256 else 0
        out.extend(
            struct.pack(
                "<BBBBHHII",
                bw, bh,
                2,          # bColorCount for 1bpp
                0,          # bReserved
                hx, hy,     # hotspot X, Y
                len(dib),
                offset,
            )
        )
        offset += len(dib)

    for dib in dibs:
        out.extend(dib)
    return bytes(out)


def riff_chunk(fourcc: bytes, payload: bytes) -> bytes:
    pad = b"\x00" if (len(payload) & 1) else b""
    return fourcc + struct.pack("<I", len(payload)) + payload + pad


def encode_ani(
    frames: Sequence[bytes],
    jif_rate: int = 1,
    rates: Sequence[int] | None = None,
    name: str = "Cross+ Invert",
    author: str = "Cross+ Invert Pack",
) -> bytes:
    """Encode a list of .cur binary frames into a valid RIFF ACON .ani file."""
    if jif_rate < 1:
        raise ValueError("Windows .ani requires jif_rate >= 1 (max native rate is 60 FPS).")
    n_frames = len(frames)
    n_steps = len(rates) if rates is not None else n_frames
    flags = 0x1  # AF_ICON

    anih_payload = struct.pack(
        "<9I",
        36,         # cbSize
        n_frames,   # nFrames
        n_steps,    # nSteps
        0,          # cx (from embedded CUR)
        0,          # cy
        1,          # cBitCount (1bpp)
        1,          # nPlanes
        jif_rate,   # JifRate (1/60s ticks; 1 = 60 FPS max)
        flags,      # flags
    )

    info_items = (
        riff_chunk(b"INAM", name.encode("ascii") + b"\x00")
        + riff_chunk(b"IART", author.encode("ascii") + b"\x00")
    )
    info_list = riff_chunk(b"LIST", b"INFO" + info_items)

    chunks = bytearray()
    chunks.extend(info_list)
    chunks.extend(riff_chunk(b"anih", anih_payload))
    if rates is not None:
        rate_payload = struct.pack(f"<{len(rates)}I", *rates)
        chunks.extend(riff_chunk(b"rate", rate_payload))

    fram_body = bytearray(b"fram")
    for cur_bytes in frames:
        fram_body.extend(riff_chunk(b"icon", cur_bytes))
    chunks.extend(riff_chunk(b"LIST", bytes(fram_body)))

    acon_body = b"ACON" + bytes(chunks)
    return b"RIFF" + struct.pack("<I", len(acon_body)) + acon_body


# ---------------------------------------------------------------------------
# Vectorized Analytical Drawing Primitives (32x32 logical coordinate space)
# ---------------------------------------------------------------------------

_COORD_CACHE: dict[tuple[int, str], tuple[np.ndarray, np.ndarray, float, float, float]] = {}


def _get_coords(size: int, parity: str) -> tuple[np.ndarray, np.ndarray, float, float, float]:
    key = (size, parity)
    if key not in _COORD_CACHE:
        scale = size / 32.0
        stroke_px = round((2.0 if parity == "even" else 1.0) * scale)
        if stroke_px % 2 == 0:
            cx = size / 2.0 - 0.5
            cy = size / 2.0 - 0.5
        else:
            cx = size / 2.0 - 1.0
            cy = size / 2.0 - 1.0
        px = np.arange(size, dtype=np.float64)
        lx = (px[None, :] - cx) / scale
        ly = (px[:, None] - cy) / scale
        _COORD_CACHE[key] = (lx, ly, cx, cy, scale)
    return _COORD_CACHE[key]


class Canvas:
    """Fast numpy-backed 1bpp analytical canvas in logical [-16, +16] space."""

    def __init__(self, size: int, parity: str = "even"):
        self.size = size
        self.lx, self.ly, self.cx, self.cy, self.scale = _get_coords(size, parity)
        self.grid = np.zeros((size, size), dtype=np.uint8)
        self.hotspot = (int(math.floor(self.cx + 0.01)), int(math.floor(self.cy + 0.01)))

    def snap_px(self, logical_val: float) -> float:
        """Snap a logical value to exact physical pixel steps for zero thickness flicker."""
        return round(logical_val * self.scale) / self.scale

    def set_hotspot_logical(self, lx: float, ly: float) -> None:
        px = int(round(self.cx + lx * self.scale))
        py = int(round(self.cy + ly * self.scale))
        self.hotspot = (max(0, min(self.size - 1, px)), max(0, min(self.size - 1, py)))

    def fill_mask(self, mask: np.ndarray, val: int = INVERT) -> None:
        self.grid[mask] = val

    def rect(self, x0: float, y0: float, x1: float, y1: float, val: int = INVERT) -> None:
        eps = 1e-6
        lo_x, hi_x = (x0, x1) if x0 <= x1 else (x1, x0)
        lo_y, hi_y = (y0, y1) if y0 <= y1 else (y1, y0)
        mx = 0.5 * (lo_x + hi_x)
        my = 0.5 * (lo_y + hi_y)
        hx = 0.5 * (hi_x - lo_x) - eps
        hy = 0.5 * (hi_y - lo_y) - eps
        mask = (np.abs(self.lx - mx) < hx) & (np.abs(self.ly - my) < hy)
        self.grid[mask] = val

    def capsule(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        half_width: float,
        val: int = INVERT,
        round_cap: bool = False,
    ) -> None:
        dx = x1 - x0
        dy = y1 - y0
        length = math.hypot(dx, dy)
        if length < 1e-9:
            mask = np.hypot(self.lx - x0, self.ly - y0) <= half_width
            self.grid[mask] = val
            return
        ux, uy = dx / length, dy / length
        eps = 1e-6
        hw = half_width - eps
        rx = self.lx - x0
        ry = self.ly - y0
        along = rx * ux + ry * uy
        if round_cap:
            t = np.clip(along, 0.0, length)
            px = x0 + t * ux
            py = y0 + t * uy
            mask = np.hypot(self.lx - px, self.ly - py) <= hw
        else:
            perp = np.abs(-rx * uy + ry * ux)
            mask = (along >= -eps) & (along <= length + eps) & (perp < hw)
        self.grid[mask] = val

    def cross(
        self,
        cx: float = 0.0,
        cy: float = 0.0,
        arm: float = 8.0,
        thickness: float = 2.0,
        gap: float = 0.0,
        val: int = INVERT,
    ) -> None:
        hw = thickness / 2.0
        if gap <= 0.0:
            self.rect(cx - arm, cy - hw, cx + arm, cy + hw, val)
            self.rect(cx - hw, cy - arm, cx + hw, cy + arm, val)
        else:
            self.rect(cx - arm, cy - hw, cx - gap, cy + hw, val)
            self.rect(cx + gap, cy - hw, cx + arm, cy + hw, val)
            self.rect(cx - hw, cy - arm, cx + hw, cy - gap, val)
            self.rect(cx - hw, cy + gap, cx + hw, cy + arm, val)

    def rotated_cross(
        self,
        cx: float,
        cy: float,
        arm: float,
        thickness: float,
        angle_rad: float,
        gap: float = 0.0,
        val: int = INVERT,
    ) -> None:
        ca = math.cos(angle_rad)
        sa = math.sin(angle_rad)
        hw = thickness / 2.0
        eps = 1e-6
        rx = self.lx - cx
        ry = self.ly - cy
        u = np.abs(rx * ca + ry * sa)
        v = np.abs(-rx * sa + ry * ca)
        in_h = (u <= arm - eps) & (v < hw - eps)
        in_v = (v <= arm - eps) & (u < hw - eps)
        if gap > 0.0:
            in_h &= u >= gap + eps
            in_v &= v >= gap + eps
        self.grid[in_h | in_v] = val

    def ring_arc(
        self,
        cx: float,
        cy: float,
        radius: float,
        thickness: float,
        start_deg: float,
        sweep_deg: float,
        val: int = INVERT,
    ) -> None:
        r_in = radius - thickness / 2.0
        r_out = radius + thickness / 2.0
        dx = self.lx - cx
        dy = self.ly - cy
        r = np.hypot(dx, dy)
        mask = (r >= r_in) & (r <= r_out)
        if sweep_deg < 360.0:
            ang = np.degrees(np.arctan2(dx, -dy)) % 360.0
            rel = (ang - (start_deg % 360.0)) % 360.0
            mask &= rel <= sweep_deg
        self.grid[mask] = val

    def dot(self, cx: float, cy: float, radius: float, val: int = INVERT) -> None:
        mask = np.hypot(self.lx - cx, self.ly - cy) <= radius
        self.grid[mask] = val

    def chevron_arrow(
        self,
        tip_x: float,
        tip_y: float,
        dir_x: float,
        dir_y: float,
        wing: float = 4.2,
        thickness: float = 1.8,
        val: int = INVERT,
    ) -> None:
        mag = math.hypot(dir_x, dir_y)
        ux, uy = dir_x / mag, dir_y / mag
        px, py = -uy, ux
        w1x = tip_x - ux * wing + px * wing
        w1y = tip_y - uy * wing + py * wing
        w2x = tip_x - ux * wing - px * wing
        w2y = tip_y - uy * wing - py * wing
        self.capsule(tip_x, tip_y, w1x, w1y, thickness / 2.0, val=val, round_cap=True)
        self.capsule(tip_x, tip_y, w2x, w2y, thickness / 2.0, val=val, round_cap=True)

    def corner_brackets(
        self,
        cx: float,
        cy: float,
        dist: float,
        leg: float,
        thickness: float = 2.0,
        val: int = INVERT,
    ) -> None:
        t = thickness
        for sx in (-1, 1):
            for sy in (-1, 1):
                x_outer = cx + sx * dist
                x_inner = cx + sx * (dist - leg)
                y_outer = cy + sy * dist
                y_t = y_outer - sy * t
                self.rect(x_outer, y_outer, x_inner, y_t, val)
                y_inner = cy + sy * (dist - leg)
                x_t = x_outer - sx * t
                self.rect(x_outer, y_outer, x_t, y_inner, val)

    def apply_outline(self) -> None:
        """Add a crisp 1px (scaled) opaque-black outline around all INVERT pixels."""
        radius = max(1, round(self.scale))
        inv = self.grid == INVERT
        h, w = inv.shape
        dilated = np.zeros_like(inv)
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                if dx * dx + dy * dy <= radius * radius + 0.5:
                    y0_s = max(0, -dy)
                    y1_s = min(h, h - dy)
                    x0_s = max(0, -dx)
                    x1_s = min(w, w - dx)
                    dilated[y0_s + dy : y1_s + dy, x0_s + dx : x1_s + dx] |= inv[y0_s:y1_s, x0_s:x1_s]
        self.grid[dilated & (self.grid == TRANS)] = BLACK


# ---------------------------------------------------------------------------
# All 17 Cursor Designs (Minimalist + Theme)
# ---------------------------------------------------------------------------

def draw_normal(size: int, outline: bool = False) -> tuple[np.ndarray, tuple[int, int]]:
    c = Canvas(size, parity="odd" if outline else "even")
    c.cross(0, 0, arm=9.0, thickness=1.0 if outline else 2.0)
    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_precision(size: int, outline: bool = False) -> tuple[np.ndarray, tuple[int, int]]:
    c = Canvas(size, parity="odd")
    c.cross(0, 0, arm=12.0, thickness=1.0, gap=2.5)
    c.rect(-0.5, -0.5, 0.5, 0.5)
    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_text(size: int, outline: bool = False) -> tuple[np.ndarray, tuple[int, int]]:
    c = Canvas(size, parity="odd" if outline else "even")
    hw = 0.5 if outline else 1.0
    c.rect(-hw, -9.5, hw, 9.5)
    c.rect(-4.0, -10.5, 4.0, -10.5 + 2.0 * hw)
    c.rect(-4.0, 10.5 - 2.0 * hw, 4.0, 10.5)
    c.rect(-3.0, -hw, 3.0, hw)
    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_unavailable(size: int, outline: bool = False) -> tuple[np.ndarray, tuple[int, int]]:
    c = Canvas(size, parity="even")
    t = 1.3 if outline else 2.0
    c.ring_arc(0, 0, radius=9.5, thickness=t, start_deg=0, sweep_deg=360)
    c.rotated_cross(0, 0, arm=6.0, thickness=t, angle_rad=math.pi / 4.0)
    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_vertical(size: int, outline: bool = False) -> tuple[np.ndarray, tuple[int, int]]:
    c = Canvas(size, parity="odd" if outline else "even")
    hw = 0.5 if outline else 1.0
    c.rect(-hw, -10.0, hw, 10.0)
    c.rect(-4.5, -hw, 4.5, hw)
    c.chevron_arrow(0.0, -11.0, 0.0, -1.0, wing=3.8, thickness=1.25 if outline else 1.9)
    c.chevron_arrow(0.0, 11.0, 0.0, 1.0, wing=3.8, thickness=1.25 if outline else 1.9)
    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_horizontal(size: int, outline: bool = False) -> tuple[np.ndarray, tuple[int, int]]:
    c = Canvas(size, parity="odd" if outline else "even")
    hw = 0.5 if outline else 1.0
    c.rect(-10.0, -hw, 10.0, hw)
    c.rect(-hw, -4.5, hw, 4.5)
    c.chevron_arrow(-11.0, 0.0, -1.0, 0.0, wing=3.8, thickness=1.25 if outline else 1.9)
    c.chevron_arrow(11.0, 0.0, 1.0, 0.0, wing=3.8, thickness=1.25 if outline else 1.9)
    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_diagonal1(size: int, outline: bool = False) -> tuple[np.ndarray, tuple[int, int]]:
    c = Canvas(size, parity="even")
    hw = 0.65 if outline else 1.0
    bar = 1.2 if outline else 2.0
    c.capsule(-8.2, -8.2, 8.2, 8.2, half_width=hw, round_cap=False)
    c.capsule(-3.0, 3.0, 3.0, -3.0, half_width=hw, round_cap=False)
    c.rect(-9.5, -9.5, -3.5, -9.5 + bar)
    c.rect(-9.5, -9.5, -9.5 + bar, -3.5)
    c.rect(3.5, 9.5 - bar, 9.5, 9.5)
    c.rect(9.5 - bar, 3.5, 9.5, 9.5)
    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_diagonal2(size: int, outline: bool = False) -> tuple[np.ndarray, tuple[int, int]]:
    c = Canvas(size, parity="even")
    hw = 0.65 if outline else 1.0
    bar = 1.2 if outline else 2.0
    c.capsule(8.2, -8.2, -8.2, 8.2, half_width=hw, round_cap=False)
    c.capsule(-3.0, -3.0, 3.0, 3.0, half_width=hw, round_cap=False)
    c.rect(3.5, -9.5, 9.5, -9.5 + bar)
    c.rect(9.5 - bar, -9.5, 9.5, -3.5)
    c.rect(-9.5, 9.5 - bar, -3.5, 9.5)
    c.rect(-9.5, 3.5, -9.5 + bar, 9.5)
    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_move(size: int, outline: bool = False) -> tuple[np.ndarray, tuple[int, int]]:
    c = Canvas(size, parity="odd" if outline else "even")
    c.cross(0, 0, arm=10.0, thickness=1.0 if outline else 2.0)
    at = 1.2 if outline else 1.8
    c.chevron_arrow(0.0, -11.5, 0.0, -1.0, wing=3.4, thickness=at)
    c.chevron_arrow(0.0, 11.5, 0.0, 1.0, wing=3.4, thickness=at)
    c.chevron_arrow(-11.5, 0.0, -1.0, 0.0, wing=3.4, thickness=at)
    c.chevron_arrow(11.5, 0.0, 1.0, 0.0, wing=3.4, thickness=at)
    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_alternate(size: int, outline: bool = False) -> tuple[np.ndarray, tuple[int, int]]:
    c = Canvas(size, parity="odd" if outline else "even")
    hw = 0.5 if outline else 1.0
    c.rect(-hw, -9.5, hw, 10.5)
    c.rect(-5.5, 3.0 - hw, 5.5, 3.0 + hw)
    c.chevron_arrow(0.0, -10.5, 0.0, -1.0, wing=4.8, thickness=1.25 if outline else 2.0)
    c.set_hotspot_logical(0.0, -10.5)
    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_handwriting(size: int, outline: bool = False) -> tuple[np.ndarray, tuple[int, int]]:
    c = Canvas(size, parity="even")
    hw = 1.15 if outline else 1.6
    c.capsule(-7.0, 7.0, 7.5, -7.5, half_width=hw, round_cap=False)
    c.capsule(-10.0, 10.0, -6.5, 6.5, half_width=0.75 if outline else 0.95, round_cap=True)
    c.capsule(2.5, -6.5, 6.5, -2.5, half_width=0.9 if outline else 0.75, val=TRANS, round_cap=False)
    if not outline:
        c.cross(-7.5, -5.5, arm=2.6, thickness=1.15)
    c.set_hotspot_logical(-10.0, 10.0)
    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def _draw_question_mark(c: Canvas, bx: float, by: float, thin: bool = False) -> None:
    if thin:
        c.rect(bx - 2.4, by - 5.0, bx + 2.4, by - 3.8)
        c.rect(bx - 2.8, by - 4.4, bx - 1.6, by - 2.6)
        c.rect(bx + 1.6, by - 4.4, bx + 2.8, by - 1.0)
        c.rect(bx - 0.6, by - 1.6, bx + 2.2, by - 0.4)
        c.rect(bx - 0.6, by - 1.2, bx + 0.6, by + 1.4)
        c.rect(bx - 0.7, by + 3.0, bx + 0.7, by + 4.4)
    else:
        c.rect(bx - 2.6, by - 5.2, bx + 2.6, by - 3.6)
        c.rect(bx - 3.2, by - 4.4, bx - 1.6, by - 2.4)
        c.rect(bx + 1.6, by - 4.4, bx + 3.2, by - 0.8)
        c.rect(bx - 0.8, by - 1.6, bx + 2.4, by + 0.0)
        c.rect(bx - 0.8, by - 1.2, bx + 0.8, by + 1.6)
        c.rect(bx - 0.9, by + 3.0, bx + 0.9, by + 4.8)


def draw_help_frame(
    size: int, frame: int, total: int, outline: bool = False
) -> tuple[np.ndarray, tuple[int, int]]:
    c = Canvas(size, parity="even")
    hx, hy = -4.0, -4.0
    c.cross(hx, hy, arm=6.5, thickness=1.2 if outline else 2.0)
    c.set_hotspot_logical(hx, hy)

    t = frame / total
    bob = c.snap_px(-1.1 * math.sin(2.0 * math.pi * t))
    _draw_question_mark(c, 6.8, 6.8 + bob, thin=outline)
    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_pin(size: int, outline: bool = False) -> tuple[np.ndarray, tuple[int, int]]:
    c = Canvas(size, parity="even")
    hx, hy = -4.0, -4.0
    c.cross(hx, hy, arm=6.5, thickness=1.2 if outline else 2.0)
    c.set_hotspot_logical(hx, hy)

    px, py = 6.8, 5.2
    c.dot(px, py, radius=3.5 if outline else 3.8, val=INVERT)
    y_in = (c.ly >= py + 1.2) & (c.ly <= py + 7.2)
    frac = np.clip((c.ly - (py + 1.2)) / 6.0, 0.0, 1.0)
    half_w = (2.8 if outline else 3.2) * (1.0 - frac) + 0.45
    c.fill_mask(y_in & (np.abs(c.lx - px) <= half_w), val=INVERT)
    c.dot(px, py, radius=1.55, val=TRANS)

    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_person(size: int, outline: bool = False) -> tuple[np.ndarray, tuple[int, int]]:
    c = Canvas(size, parity="even")
    hx, hy = -4.0, -4.0
    c.cross(hx, hy, arm=6.5, thickness=1.2 if outline else 2.0)
    c.set_hotspot_logical(hx, hy)

    ux, uy = 6.8, 4.0
    c.dot(ux, uy, radius=2.15 if outline else 2.45, val=INVERT)
    dy = c.ly - (uy + 7.4)
    dx = c.lx - ux
    rx = 4.0 if outline else 4.4
    mask = (c.ly >= uy + (3.8 if outline else 3.4)) & (c.ly <= uy + 7.4) & (((dx / rx) ** 2 + (dy / 3.8) ** 2) <= 1.0)
    c.fill_mask(mask, val=INVERT)

    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_working_frame(
    size: int, frame: int, total: int, outline: bool = False
) -> tuple[np.ndarray, tuple[int, int]]:
    """Working in Background: Steady + with ultra-smooth 60fps orbital spinner arc."""
    c = Canvas(size, parity="even")
    c.cross(0, 0, arm=6.0, thickness=1.2 if outline else 2.0)

    t = frame / total
    start_deg = t * 360.0
    sweep = 120.0 + 30.0 * math.sin(2.0 * math.pi * t)
    ring_t = 1.4 if outline else 2.15
    c.ring_arc(0, 0, radius=11.0, thickness=ring_t, start_deg=start_deg, sweep_deg=sweep)

    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_busy_frame(
    size: int, frame: int, total: int, outline: bool = False
) -> tuple[np.ndarray, tuple[int, int]]:
    """Busy: Ultra-smooth 60fps eased 90-degree rotating + cross framed by 4 corner dots."""
    c = Canvas(size, parity="even")
    t = frame / total
    sine_ease = 0.5 * (1.0 - math.cos(math.pi * t))
    u = 0.25 * t + 0.75 * sine_ease

    angle = u * (math.pi / 2.0)
    diag_boost = 0.22 * math.sin(2.0 * angle)
    base_t = 1.3 if outline else 2.05
    arm = 7.8 - 0.6 * math.sin(2.0 * angle)
    c.rotated_cross(0, 0, arm=arm, thickness=base_t + diag_boost, angle_rad=angle)

    d = 10.5
    dot_r = 0.75 if outline else 1.0
    for sx in (-1, 1):
        for sy in (-1, 1):
            c.rect(sx * d - dot_r, sy * d - dot_r, sx * d + dot_r, sy * d + dot_r)

    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


def draw_link_frame(
    size: int, frame: int, total: int, outline: bool = False
) -> tuple[np.ndarray, tuple[int, int]]:
    """Link Select: Steady + with scale-snapped 60fps breathing corner focus brackets."""
    c = Canvas(size, parity="even")
    c.cross(0, 0, arm=6.0, thickness=1.2 if outline else 2.0)

    t = frame / total
    breath = 0.5 * (1.0 - math.cos(2.0 * math.pi * t))
    # Snap outer edge to exact physical pixels (super smooth on HiDPI, zero flicker at 32px!)
    dist = c.snap_px(11.0 - 2.0 * breath)
    thick = c.snap_px(1.2 if outline else 2.0)
    c.corner_brackets(0, 0, dist=dist, leg=3.8, thickness=max(1.0 / c.scale, thick))

    if outline:
        c.apply_outline()
    return c.grid, c.hotspot


# ---------------------------------------------------------------------------
# Pack Builder, Install.inf, PowerShell Apply Script, and Preview Renderer
# ---------------------------------------------------------------------------

def get_cursor_specs(high_fps: bool = True):
    """
    high_fps=True  -> Native Windows .ani max: 60 FPS (JifRate=1), 48-60 frames/cycle.
    high_fps=False -> Classic Aero speed: 12-20 FPS (JifRate=3..5), 12-16 frames/cycle.
    """
    if high_fps:
        return [
            ("normal.cur",      "Arrow",       "Normal Select",         "cur", draw_normal,         1, 0),
            ("help.ani",        "Help",        "Help Select",           "ani", draw_help_frame,    60, 1),
            ("working.ani",     "AppStarting", "Working in Background", "ani", draw_working_frame, 48, 1),
            ("busy.ani",        "Wait",        "Busy",                  "ani", draw_busy_frame,    48, 1),
            ("precision.cur",   "Crosshair",   "Precision Select",      "cur", draw_precision,      1, 0),
            ("text.cur",        "IBeam",       "Text Select",           "cur", draw_text,           1, 0),
            ("handwriting.cur", "NWPen",       "Handwriting",           "cur", draw_handwriting,    1, 0),
            ("unavailable.cur", "No",          "Unavailable",           "cur", draw_unavailable,    1, 0),
            ("vertical.cur",    "SizeNS",      "Vertical Resize",       "cur", draw_vertical,       1, 0),
            ("horizontal.cur",  "SizeWE",      "Horizontal Resize",     "cur", draw_horizontal,     1, 0),
            ("diagonal1.cur",   "SizeNWSE",    "Diagonal Resize 1",     "cur", draw_diagonal1,      1, 0),
            ("diagonal2.cur",   "SizeNESW",    "Diagonal Resize 2",     "cur", draw_diagonal2,      1, 0),
            ("move.cur",        "SizeAll",     "Move",                  "cur", draw_move,           1, 0),
            ("alternate.cur",   "UpArrow",     "Alternate Select",      "cur", draw_alternate,      1, 0),
            ("link.ani",        "Hand",        "Link Select",           "ani", draw_link_frame,    48, 1),
            ("pin.cur",         "Pin",         "Location Select",       "cur", draw_pin,            1, 0),
            ("person.cur",      "Person",      "Person Select",         "cur", draw_person,         1, 0),
        ]
    return [
        ("normal.cur",      "Arrow",       "Normal Select",         "cur", draw_normal,         1, 0),
        ("help.ani",        "Help",        "Help Select",           "ani", draw_help_frame,    12, 5),
        ("working.ani",     "AppStarting", "Working in Background", "ani", draw_working_frame, 16, 3),
        ("busy.ani",        "Wait",        "Busy",                  "ani", draw_busy_frame,    16, 3),
        ("precision.cur",   "Crosshair",   "Precision Select",      "cur", draw_precision,      1, 0),
        ("text.cur",        "IBeam",       "Text Select",           "cur", draw_text,           1, 0),
        ("handwriting.cur", "NWPen",       "Handwriting",           "cur", draw_handwriting,    1, 0),
        ("unavailable.cur", "No",          "Unavailable",           "cur", draw_unavailable,    1, 0),
        ("vertical.cur",    "SizeNS",      "Vertical Resize",       "cur", draw_vertical,       1, 0),
        ("horizontal.cur",  "SizeWE",      "Horizontal Resize",     "cur", draw_horizontal,     1, 0),
        ("diagonal1.cur",   "SizeNWSE",    "Diagonal Resize 1",     "cur", draw_diagonal1,      1, 0),
        ("diagonal2.cur",   "SizeNESW",    "Diagonal Resize 2",     "cur", draw_diagonal2,      1, 0),
        ("move.cur",        "SizeAll",     "Move",                  "cur", draw_move,           1, 0),
        ("alternate.cur",   "UpArrow",     "Alternate Select",      "cur", draw_alternate,      1, 0),
        ("link.ani",        "Hand",        "Link Select",           "ani", draw_link_frame,    12, 4),
        ("pin.cur",         "Pin",         "Location Select",       "cur", draw_pin,            1, 0),
        ("person.cur",      "Person",      "Person Select",         "cur", draw_person,         1, 0),
    ]


def write_install_inf(out_dir: Path, scheme_name: str, folder_name: str) -> None:
    keys = [
        ("pointer",      "normal.cur"),
        ("help",         "help.ani"),
        ("work",         "working.ani"),
        ("busy",         "busy.ani"),
        ("cross",        "precision.cur"),
        ("text",         "text.cur"),
        ("hand",         "handwriting.cur"),
        ("unavailiable", "unavailable.cur"),
        ("vert",         "vertical.cur"),
        ("horz",         "horizontal.cur"),
        ("dgn1",         "diagonal1.cur"),
        ("dgn2",         "diagonal2.cur"),
        ("move",         "move.cur"),
        ("alternate",    "alternate.cur"),
        ("link",         "link.ani"),
        ("pin",          "pin.cur"),
        ("person",       "person.cur"),
    ]
    scheme_list = ",".join(f"%10%\\%CUR_DIR%\\%{k}%" for k, _ in keys)
    copy_lines = "\n".join(f"%{k}%" for k, _ in keys)
    str_lines = "\n".join(f'{k:<13} = "{fn}"' for k, fn in keys)

    inf = f"""; {scheme_name} - Minimalist Cross (+) Inverted Windows Cursor Scheme (60 FPS .ani)
; Right-click this file -> Install (Windows 11: Show more options -> Install)
; Then select "{scheme_name}" in Mouse Properties -> Pointers.

[Version]
signature="$CHICAGO$"

[DefaultInstall]
CopyFiles = Scheme.Cur
AddReg    = Scheme.Reg

[DestinationDirs]
Scheme.Cur = 10,"%CUR_DIR%"

[Scheme.Reg]
HKCU,"Control Panel\\Cursors\\Schemes","%SCHEME_NAME%",,"{scheme_list}"

[Scheme.Cur]
{copy_lines}

[Strings]
CUR_DIR       = "Cursors\\{folder_name}"
SCHEME_NAME   = "{scheme_name}"
{str_lines}
"""
    (out_dir / "Install.inf").write_text(inf, encoding="utf-8", newline="\r\n")


def write_apply_ps1(out_dir: Path, scheme_name: str, folder_name: str, specs) -> None:
    reg_entries = "\n".join(
        f'    "{role}" = Join-Path $InstallDir "{fn}"'
        for fn, role, _, _, _, _, _ in specs
    )
    scheme_order = ", ".join(f'"{fn}"' for fn, _, _, _, _, _, _ in specs)

    ps1 = f"""<#
.SYNOPSIS
    Installs and immediately activates the "{scheme_name}" cursor scheme (no Admin required).
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\\Apply-Cursor.ps1
    powershell -ExecutionPolicy Bypass -File .\\Apply-Cursor.ps1 -RestoreDefault
#>
param(
    [switch]$RestoreDefault
)

$ErrorActionPreference = "Stop"

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class CursorRefresh {{
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SystemParametersInfo(uint uiAction, uint uiParam, IntPtr pvParam, uint fWinIni);
    public static void Reload() {{
        SystemParametersInfo(0x0057, 0, IntPtr.Zero, 0x01 | 0x02);
    }}
}}
"@

$RegPath = "HKCU:\\Control Panel\\Cursors"

if ($RestoreDefault) {{
    $roles = @("Arrow","Help","AppStarting","Wait","Crosshair","IBeam","NWPen","No","SizeNS","SizeWE","SizeNWSE","SizeNESW","SizeAll","UpArrow","Hand","Pin","Person")
    foreach ($r in $roles) {{
        Set-ItemProperty -Path $RegPath -Name $r -Value "" -Type ExpandString
    }}
    Set-ItemProperty -Path $RegPath -Name "(Default)" -Value "Windows Default"
    Set-ItemProperty -Path $RegPath -Name "Scheme Source" -Value 0
    [CursorRefresh]::Reload()
    Write-Host "Restored Windows Default cursor scheme." -ForegroundColor Green
    exit 0
}}

$SrcDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$InstallDir = Join-Path $env:LOCALAPPDATA "Cursors\\{folder_name}"
New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null

$Files = @({scheme_order})
foreach ($f in $Files) {{
    Copy-Item -Path (Join-Path $SrcDir $f) -Destination (Join-Path $InstallDir $f) -Force
}}

$Map = @{{
{reg_entries}
}}

foreach ($kv in $Map.GetEnumerator()) {{
    Set-ItemProperty -Path $RegPath -Name $kv.Key -Value $kv.Value -Type ExpandString
}}

$SchemePath = "HKCU:\\Control Panel\\Cursors\\Schemes"
if (-not (Test-Path $SchemePath)) {{
    New-Item -Path $SchemePath -Force | Out-Null
}}
$SchemeValue = ($Files | ForEach-Object {{ Join-Path $InstallDir $_ }}) -join ","
Set-ItemProperty -Path $SchemePath -Name "{scheme_name}" -Value $SchemeValue -Type ExpandString
Set-ItemProperty -Path $RegPath -Name "(Default)" -Value "{scheme_name}"
Set-ItemProperty -Path $RegPath -Name "Scheme Source" -Value 1

[CursorRefresh]::Reload()
Write-Host "Applied '{scheme_name}' cursor scheme! Installed to: $InstallDir" -ForegroundColor Cyan
"""
    (out_dir / "Apply-Cursor.ps1").write_text(ps1, encoding="utf-8")


def composite_on_bg(grid: np.ndarray, bg_rgb: tuple[int, int, int], scale: int = 2) -> Image.Image:
    h, w = grid.shape
    out = np.empty((h, w, 3), dtype=np.uint8)
    out[:, :] = bg_rgb
    out[grid == INVERT] = (255 - bg_rgb[0], 255 - bg_rgb[1], 255 - bg_rgb[2])
    out[grid == BLACK] = (0, 0, 0)
    out[grid == WHITE] = (255, 255, 255)
    img = Image.fromarray(out, mode="RGB")
    if scale > 1:
        img = img.resize((w * scale, h * scale), Image.Resampling.NEAREST)
    return img


def composite_on_split_bg(grid: np.ndarray, scale: int = 2) -> Image.Image:
    h, w = grid.shape
    bg = np.empty((h, w, 3), dtype=np.uint8)
    bg[: h // 2, : w // 2] = (245, 245, 245)
    bg[: h // 2, w // 2 :] = (24, 24, 28)
    bg[h // 2 :, : w // 2] = (36, 98, 210)
    bg[h // 2 :, w // 2 :] = (225, 165, 40)
    out = bg.copy()
    out[grid == INVERT] = 255 - bg[grid == INVERT]
    out[grid == BLACK] = (0, 0, 0)
    out[grid == WHITE] = (255, 255, 255)
    img = Image.fromarray(out, mode="RGB")
    if scale > 1:
        img = img.resize((w * scale, h * scale), Image.Resampling.NEAREST)
    return img


def render_preview_sheet(
    preview_grids: list[tuple[str, str, np.ndarray]],
    out_path: Path,
    title: str,
) -> None:
    cols = 6
    rows = math.ceil(len(preview_grids) / cols)
    tile_w = 180
    tile_h = 112
    pad = 16
    header_h = 46

    W = pad + cols * (tile_w + pad)
    H = header_h + rows * (tile_h + pad) + pad
    sheet = Image.new("RGB", (W, H), (18, 19, 24))
    draw = ImageDraw.Draw(sheet)
    draw.text((pad, 14), f"{title}  (Hardware XOR Invert: Light | Dark | 4-Color Split)", fill=(235, 238, 245))

    for idx, (fn, label, grid32) in enumerate(preview_grids):
        r = idx // cols
        c = idx % cols
        x0 = pad + c * (tile_w + pad)
        y0 = header_h + r * (tile_h + pad)
        draw.rounded_rectangle([x0, y0, x0 + tile_w, y0 + tile_h], radius=8, fill=(30, 32, 40), outline=(55, 58, 72))
        draw.text((x0 + 8, y0 + 6), f"{label}", fill=(235, 238, 245))
        draw.text((x0 + 8, y0 + 20), f"{fn}", fill=(135, 145, 165))

        sw_y = y0 + 40
        sheet.paste(composite_on_bg(grid32, (246, 246, 248), 1).resize((48, 48), Image.Resampling.NEAREST), (x0 + 10, sw_y))
        sheet.paste(composite_on_bg(grid32, (20, 20, 24), 1).resize((48, 48), Image.Resampling.NEAREST), (x0 + 66, sw_y))
        sheet.paste(composite_on_split_bg(grid32, 1).resize((48, 48), Image.Resampling.NEAREST), (x0 + 122, sw_y))

    sheet.save(out_path)


def render_anim_strip(
    anim_frames_map: dict[str, tuple[list[np.ndarray], int]],
    out_path: Path,
    title: str,
) -> None:
    """Sample up to 16 evenly-spaced keyframes per animation for a clean readable strip."""
    samples = 16
    cell = 52
    label_w = 132
    pad = 12
    header_h = 36

    W = label_w + samples * (cell + 4) + pad
    H = header_h + len(anim_frames_map) * (cell + pad) + pad
    img = Image.new("RGB", (W, H), (18, 19, 24))
    draw = ImageDraw.Draw(img)
    draw.text((pad, 10), f"{title} - Animated Cursor Keyframe Strips", fill=(235, 238, 245))

    for row_i, (fn, (frames32, jif)) in enumerate(anim_frames_map.items()):
        y0 = header_h + row_i * (cell + pad)
        fps = 60 // jif
        draw.text((pad, y0 + 12), f"{fn}\n{len(frames32)}f @ {fps}fps", fill=(215, 220, 230))
        n = len(frames32)
        for si in range(samples):
            fi = int(si * n / samples)
            x0 = label_w + si * (cell + 4)
            tile = composite_on_split_bg(frames32[fi], 1).resize((cell, cell), Image.Resampling.NEAREST)
            img.paste(tile, (x0, y0))

    img.save(out_path)


def render_anim_gif(
    anim_frames_map: dict[str, tuple[list[np.ndarray], int]],
    out_path: Path,
) -> None:
    """Render a smooth animated GIF preview (50fps = GIF viewer max) showing 64px crisp cursors."""
    names = list(anim_frames_map.keys())
    tile = 96
    pad = 16
    W = pad + len(names) * (tile + pad)
    H = tile + 42

    total_steps = 48
    gif_frames: list[Image.Image] = []
    for step in range(total_steps):
        canvas = Image.new("RGB", (W, H), (22, 24, 30))
        draw = ImageDraw.Draw(canvas)
        for i, fn in enumerate(names):
            frames_hi, jif = anim_frames_map[fn]
            idx = int((step / total_steps) * len(frames_hi)) % len(frames_hi)
            x0 = pad + i * (tile + pad)
            draw.text((x0 + 4, 8), f"{fn} ({60 // jif}fps)", fill=(230, 234, 242))
            tile_im = composite_on_split_bg(frames_hi[idx], scale=1).resize((tile, tile), Image.Resampling.NEAREST)
            canvas.paste(tile_im, (x0, 28))
        gif_frames.append(canvas)

    gif_frames[0].save(
        out_path,
        save_all=True,
        append_images=gif_frames[1:],
        duration=20,  # 20ms = 50 FPS (browser/viewer max for GIF)
        loop=0,
    )


def _load_font(candidates: Sequence[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    fonts_dir = Path(r"C:\Windows\Fonts")
    for name in candidates:
        p = fonts_dir / name
        if p.exists():
            return ImageFont.truetype(str(p), size=size)
    return ImageFont.load_default()


def _composite_grid_onto_rgb(bg_rgb: np.ndarray, grid: np.ndarray, top_y: int, left_x: int) -> None:
    """Apply real 1bpp Windows XOR/Black/White cursor pixels onto an RGB numpy image in-place."""
    gh, gw = grid.shape
    H, W, _ = bg_rgb.shape
    y0 = max(0, top_y)
    x0 = max(0, left_x)
    y1 = min(H, top_y + gh)
    x1 = min(W, left_x + gw)
    if y0 >= y1 or x0 >= x1:
        return
    sub_g = grid[y0 - top_y : y1 - top_y, x0 - left_x : x1 - left_x]
    sub_bg = bg_rgb[y0:y1, x0:x1]
    inv_mask = sub_g == INVERT
    if np.any(inv_mask):
        sub_bg[inv_mask] = 255 - sub_bg[inv_mask]
    blk_mask = sub_g == BLACK
    if np.any(blk_mask):
        sub_bg[blk_mask] = (0, 0, 0)
    wht_mask = sub_g == WHITE
    if np.any(wht_mask):
        sub_bg[wht_mask] = (255, 255, 255)


def render_showcase_1080p_gif(
    all_cursors_96: list[tuple[str, str, str, list[np.ndarray], int]],
    out_path: Path,
    title: str,
    subtitle: str,
) -> None:
    """
    Render a crisp 1920x1080 animated GIF showcasing all 17 cursors (with labels below)
    plus an 18th Live XOR Invert demo card in a clean 6x3 gallery grid.
    """
    W, H = 1920, 1080
    total_steps = 48

    font_title = _load_font(["segoeuib.ttf", "arialbd.ttf"], 34)
    font_sub = _load_font(["segoeui.ttf", "arial.ttf"], 16)
    font_pill = _load_font(["segoeuib.ttf", "arialbd.ttf"], 13)
    font_label = _load_font(["segoeuib.ttf", "arialbd.ttf"], 18)
    font_file = _load_font(["CascadiaMono.ttf", "consola.ttf", "segoeui.ttf"], 14)
    font_footer = _load_font(["segoeui.ttf", "arial.ttf"], 14)

    # Colors
    bg_color = (13, 15, 20)
    card_bg = (22, 25, 34)
    card_border = (40, 45, 60)
    card_border_ani = (58, 86, 132)
    light_bg = (242, 244, 248)
    dark_bg = (15, 17, 23)
    text_main = (238, 241, 247)
    text_muted = (138, 148, 170)
    accent_blue = (108, 182, 255)

    # 1) Render static base layer once
    base_img = Image.new("RGB", (W, H), bg_color)
    draw = ImageDraw.Draw(base_img)

    # Header emblem (+)
    ex, ey = 70, 56
    draw.rectangle([ex - 16, ey - 3, ex + 16, ey + 3], fill=text_main)
    draw.rectangle([ex - 3, ey - 16, ex + 3, ey + 16], fill=text_main)

    draw.text((104, 27), title, fill=text_main, font=font_title)
    draw.text((104, 68), subtitle, fill=text_muted, font=font_sub)

    # Header right pills
    pills = [("1bpp XOR Invert", (30, 35, 48), text_main), ("60 FPS .ani", (26, 46, 76), accent_blue), ("32-128px DPI", (30, 35, 48), text_main)]
    px_right = W - 55
    for ptext, pfill, ptcol in reversed(pills):
        bbox = draw.textbbox((0, 0), ptext, font=font_pill)
        pw = (bbox[2] - bbox[0]) + 24
        ph = 30
        px0 = px_right - pw
        py0 = 41
        draw.rounded_rectangle([px0, py0, px_right, py0 + ph], radius=15, fill=pfill, outline=(56, 64, 86))
        draw.text((px0 + 12, py0 + 6), ptext, fill=ptcol, font=font_pill)
        px_right = px0 - 10

    # Subtle header divider
    draw.line([(55, 102), (W - 55, 102)], fill=(30, 34, 46), width=1)

    # Grid geometry: 6 cols x 3 rows = 18 cards
    cols, rows = 6, 3
    start_x, start_y = 55, 118
    gap_x, gap_y = 20, 20
    card_w, card_h = 285, 294

    # Stage inside each card
    stage_pad = 14
    stage_w = card_w - 2 * stage_pad  # 257
    stage_h = 196
    half_w = stage_w // 2             # 128

    # Record dynamic slots to update per animation frame
    dynamic_ani_slots: list[tuple[int, int, list[np.ndarray]]] = []

    def draw_card_chrome(slot_idx: int, label: str, sublabel: str, is_ani: bool = False, is_demo: bool = False):
        r = slot_idx // cols
        c = slot_idx % cols
        x0 = start_x + c * (card_w + gap_x)
        y0 = start_y + r * (card_h + gap_y)
        border = card_border_ani if (is_ani or is_demo) else card_border
        draw.rounded_rectangle([x0, y0, x0 + card_w, y0 + card_h], radius=14, fill=card_bg, outline=border, width=1)

        sx0, sy0 = x0 + stage_pad, y0 + stage_pad
        if not is_demo:
            # Left Light half + Right Dark half
            draw.rectangle([sx0, sy0, sx0 + half_w - 1, sy0 + stage_h - 1], fill=light_bg)
            draw.rectangle([sx0 + half_w, sy0, sx0 + stage_w - 1, sy0 + stage_h - 1], fill=dark_bg)
            # Subtle border around stage
            draw.rectangle([sx0, sy0, sx0 + stage_w - 1, sy0 + stage_h - 1], outline=(46, 52, 68), width=1)

        if is_ani:
            # Crisp small badge in top-right of dark stage
            bx1 = sx0 + stage_w - 8
            by0 = sy0 + 8
            btxt = "60 FPS"
            bb = draw.textbbox((0, 0), btxt, font=font_pill)
            bw = (bb[2] - bb[0]) + 14
            bh = 22
            draw.rounded_rectangle([bx1 - bw, by0, bx1, by0 + bh], radius=6, fill=(24, 44, 74), outline=(64, 108, 170))
            draw.text((bx1 - bw + 7, by0 + 2), btxt, fill=accent_blue, font=font_pill)

        # Centered labels BELOW the cursor preview
        cx_card = x0 + card_w // 2
        lb = draw.textbbox((0, 0), label, font=font_label)
        lw = lb[2] - lb[0]
        draw.text((cx_card - lw // 2, y0 + stage_pad + stage_h + 14), label, fill=text_main, font=font_label)

        sb = draw.textbbox((0, 0), sublabel, font=font_file)
        sw = sb[2] - sb[0]
        scol = accent_blue if (is_ani or is_demo) else text_muted
        draw.text((cx_card - sw // 2, y0 + stage_pad + stage_h + 44), sublabel, fill=scol, font=font_file)
        return sx0, sy0

    # Place all 17 cursors
    normal_grid_96 = all_cursors_96[0][3][0]
    base_arr = np.array(base_img)

    for idx, (fn, label, kind, frames96, jif) in enumerate(all_cursors_96):
        is_ani = kind == "ani"
        sub = f"{fn}  ({60 // jif}fps)" if is_ani else fn
        sx0, sy0 = draw_card_chrome(idx, label, sub, is_ani=is_ani)
        if not is_ani:
            # Bake static cursor onto both Light & Dark halves directly
            # Re-sync pillow -> numpy after chrome drawing at end of loop instead
            pass
        dynamic_ani_slots.append((sx0, sy0, frames96 if is_ani else [frames96[0]]))

    # Slot 18 (index 17): Live XOR Invert multi-color demo card
    demo_sx0, demo_sy0 = draw_card_chrome(17, "Live XOR Invert", "Auto-inverts any color", is_demo=True)

    # Draw 5 vertical color stripes inside Slot 18 stage
    demo_colors = [
        (242, 244, 248),  # Light
        (15, 17, 23),     # Dark
        (37, 99, 235),    # Cobalt Blue
        (220, 38, 38),    # Red
        (234, 179, 8),    # Amber Gold
    ]
    stripe_w = stage_w / len(demo_colors)
    for bi, col in enumerate(demo_colors):
        x_a = int(round(demo_sx0 + bi * stripe_w))
        x_b = int(round(demo_sx0 + (bi + 1) * stripe_w)) - 1
        draw.rectangle([x_a, demo_sy0, x_b, demo_sy0 + stage_h - 1], fill=col)
    draw.rectangle([demo_sx0, demo_sy0, demo_sx0 + stage_w - 1, demo_sy0 + stage_h - 1], outline=(58, 86, 132), width=1)

    # Footer caption
    footer_txt = "Left half: Light UI (#F2F4F8)   |   Right half: Dark UI (#0F1117)   |   All 17 cursors use native Windows 1bpp hardware XOR inversion"
    fb = draw.textbbox((0, 0), footer_txt, font=font_footer)
    fw = fb[2] - fb[0]
    draw.text(((W - fw) // 2, H - 30), footer_txt, fill=(104, 112, 132), font=font_footer)

    # Bake static .cur cards onto base_arr once so only animated cards redraw per frame
    base_arr = np.array(base_img)
    ani_only_slots: list[tuple[int, int, list[np.ndarray]]] = []
    cur_size = 96

    for idx, (fn, _label, kind, frames96, _jif) in enumerate(all_cursors_96):
        sx0, sy0, f_list = dynamic_ani_slots[idx]
        left_cx = sx0 + (half_w - cur_size) // 2
        right_cx = sx0 + half_w + ((stage_w - half_w) - cur_size) // 2
        cy = sy0 + (stage_h - cur_size) // 2
        if kind == "cur":
            _composite_grid_onto_rgb(base_arr, f_list[0], cy, left_cx)
            _composite_grid_onto_rgb(base_arr, f_list[0], cy, right_cx)
        else:
            ani_only_slots.append((sx0, sy0, f_list))

    # Build a single crisp global 256-color palette covering base + all demo colors + their exact XOR inversions
    palette_sample = base_arr.copy()
    # Stamp demo cursor over multiple stripes in a sample image so all inverted stripe colors enter the palette
    demo_cy = demo_sy0 + (stage_h - cur_size) // 2
    for sample_frac in (0.15, 0.5, 0.85):
        demo_x = demo_sx0 + int(sample_frac * (stage_w - cur_size))
        _composite_grid_onto_rgb(palette_sample, normal_grid_96, demo_cy, demo_x)
    palette_img = Image.fromarray(palette_sample, mode="RGB").quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)

    # Render all 48 frames using the exact shared palette (zero flicker, tight delta LZW compression!)
    gif_frames: list[Image.Image] = []
    for step in range(total_steps):
        frame_arr = base_arr.copy()

        # Update the 4 animated .ani cursor cards
        for sx0, sy0, f_list in ani_only_slots:
            fi = int((step / total_steps) * len(f_list)) % len(f_list)
            g = f_list[fi]
            left_cx = sx0 + (half_w - cur_size) // 2
            right_cx = sx0 + half_w + ((stage_w - half_w) - cur_size) // 2
            cy = sy0 + (stage_h - cur_size) // 2
            _composite_grid_onto_rgb(frame_arr, g, cy, left_cx)
            _composite_grid_onto_rgb(frame_arr, g, cy, right_cx)

        # Update Slot 18 Live XOR Invert demo: smooth cosine glide left -> right -> left
        glide = 0.5 * (1.0 - math.cos(2.0 * math.pi * (step / total_steps)))
        margin_demo = 6
        demo_x = demo_sx0 + margin_demo + int(round(glide * (stage_w - cur_size - 2 * margin_demo)))
        _composite_grid_onto_rgb(frame_arr, normal_grid_96, demo_cy, demo_x)

        rgb_im = Image.fromarray(frame_arr, mode="RGB")
        pal_im = rgb_im.quantize(palette=palette_img, dither=Image.Dither.NONE)
        gif_frames.append(pal_im)

    gif_frames[0].save(
        out_path,
        save_all=True,
        append_images=gif_frames[1:],
        duration=20,  # 20ms = 50 FPS (GIF viewer max)
        loop=0,
        optimize=True,
        disposal=1,
    )


def build_pack(out_dir: Path, scheme_name: str, folder_name: str, outline: bool = False, high_fps: bool = True) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    specs = get_cursor_specs(high_fps=high_fps)
    preview_grids: list[tuple[str, str, np.ndarray]] = []
    anim_strips: dict[str, tuple[list[np.ndarray], int]] = {}
    anim_gifs: dict[str, tuple[list[np.ndarray], int]] = {}
    all_cursors_96: list[tuple[str, str, str, list[np.ndarray], int]] = []

    for fn, _role, label, kind, draw_fn, n_frames, jif_rate in specs:
        target = out_dir / fn
        if kind == "cur":
            entries = [draw_fn(s, outline=outline) for s in SIZES]
            target.write_bytes(encode_cur(entries))
            preview_grids.append((fn, label, entries[-1][0]))
            all_cursors_96.append((fn, label, kind, [entries[1][0]], jif_rate))  # 96px native
        else:
            ani_frames: list[bytes] = []
            frames32: list[np.ndarray] = []
            frames64: list[np.ndarray] = []
            frames96: list[np.ndarray] = []
            for f in range(n_frames):
                entries = [draw_fn(s, f, n_frames, outline=outline) for s in SIZES]
                ani_frames.append(encode_cur(entries))
                frames96.append(entries[1][0])  # 96px native for 1920x1080 showcase
                frames64.append(entries[2][0])  # 64px for compact GIF preview
                frames32.append(entries[-1][0])  # 32px for contact sheet
            target.write_bytes(
                encode_ani(
                    ani_frames,
                    jif_rate=jif_rate,
                    name=f"{scheme_name} - {label}",
                    author=scheme_name,
                )
            )
            preview_grids.append((fn, label, frames32[0]))
            anim_strips[fn] = (frames32, jif_rate)
            anim_gifs[fn] = (frames64, jif_rate)
            all_cursors_96.append((fn, label, kind, frames96, jif_rate))

    write_install_inf(out_dir, scheme_name, folder_name)
    write_apply_ps1(out_dir, scheme_name, folder_name, specs)

    preview_dir = out_dir / "previews"
    preview_dir.mkdir(exist_ok=True)
    render_preview_sheet(preview_grids, preview_dir / "preview_all.png", scheme_name)
    render_anim_strip(anim_strips, preview_dir / "preview_animations.png", scheme_name)
    render_anim_gif(anim_gifs, preview_dir / "preview_animations.gif")
    sub_desc = (
        "Minimalist Cross (+) Hardware XOR Inverted Windows Cursor Pack  |  17 Cursors  |  "
        + ("High-Contrast Outlined" if outline else "Pure Invert")
    )
    render_showcase_1080p_gif(all_cursors_96, preview_dir / "preview_1920x1080.gif", scheme_name, sub_desc)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Cross+ Invert Windows cursor pack.")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="Root output directory.",
    )
    parser.add_argument(
        "--with-outline-variant",
        action="store_true",
        help="Also generate a high-contrast black-outlined inverted variant.",
    )
    parser.add_argument(
        "--classic-fps",
        action="store_true",
        help="Use classic 12-20 FPS (JifRate 3-5) instead of native max 60 FPS (JifRate=1).",
    )
    args = parser.parse_args()
    high_fps = not args.classic_fps

    pure_dir = args.out / "CrossPlus-Invert"
    build_pack(pure_dir, scheme_name="Cross+ Invert", folder_name="CrossPlus-Invert", outline=False, high_fps=high_fps)
    print(f"Generated Pure Invert pack ({'60fps' if high_fps else 'classic'}) -> {pure_dir}")

    if args.with_outline_variant:
        out_dir = args.out / "CrossPlus-Invert-Outlined"
        build_pack(out_dir, scheme_name="Cross+ Invert (Outlined)", folder_name="CrossPlus-Invert-Outlined", outline=True, high_fps=high_fps)
        print(f"Generated Outlined Invert pack ({'60fps' if high_fps else 'classic'}) -> {out_dir}")


if __name__ == "__main__":
    main()
