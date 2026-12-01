"""
ui_icons.py - High-DPI Vector Icon Renderer for MobMic Desktop UI
Renders crisp, anti-aliased icons via Pillow supersampling without emojis.
"""

import math
from PIL import Image, ImageDraw
import customtkinter as ctk

SCALE = 4


def _new_canvas(size: int) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
    px = size * SCALE
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img), px


def _finish(img: Image.Image, size: int) -> ctk.CTkImage:
    resized = img.resize((size, size), Image.Resampling.LANCZOS)
    return ctk.CTkImage(light_image=resized, dark_image=resized, size=(size, size))


def make_dot_icon(color: str, size: int = 10) -> ctk.CTkImage:
    img, draw, px = _new_canvas(size)
    pad = SCALE
    draw.ellipse((pad, pad, px - pad, px - pad), fill=color)
    return _finish(img, size)


def make_mic_icon(color: str = "#E9FFDB", size: int = 20) -> ctk.CTkImage:
    img, draw, px = _new_canvas(size)
    w = max(2, round(1.8 * SCALE))
    # Capsule
    draw.rounded_rectangle(
        (px * 0.36, px * 0.12, px * 0.64, px * 0.56),
        radius=px * 0.14,
        outline=color,
        width=w,
    )
    # Cradle arc
    draw.arc(
        (px * 0.22, px * 0.28, px * 0.78, px * 0.70),
        start=0,
        end=180,
        fill=color,
        width=w,
    )
    # Stem & base
    draw.line((px * 0.50, px * 0.70, px * 0.50, px * 0.88), fill=color, width=w)
    draw.line((px * 0.34, px * 0.88, px * 0.66, px * 0.88), fill=color, width=w)
    return _finish(img, size)


def make_phone_icon(color: str = "#E9FFDB", size: int = 18) -> ctk.CTkImage:
    img, draw, px = _new_canvas(size)
    w = max(2, round(1.7 * SCALE))
    draw.rounded_rectangle(
        (px * 0.26, px * 0.10, px * 0.74, px * 0.90),
        radius=px * 0.10,
        outline=color,
        width=w,
    )
    draw.line((px * 0.44, px * 0.78, px * 0.56, px * 0.78), fill=color, width=w)
    return _finish(img, size)


def make_sliders_icon(color: str = "#E9FFDB", size: int = 18) -> ctk.CTkImage:
    img, draw, px = _new_canvas(size)
    w = max(2, round(1.7 * SCALE))
    ys = [0.25, 0.50, 0.75]
    knobs = [0.35, 0.68, 0.45]
    r = px * 0.08
    for y_frac, k_frac in zip(ys, knobs):
        y = px * y_frac
        kx = px * k_frac
        draw.line((px * 0.12, y, kx - r, y), fill=color, width=w)
        draw.line((kx + r, y, px * 0.88, y), fill=color, width=w)
        draw.ellipse((kx - r, y - r, kx + r, y + r), outline=color, width=w)
    return _finish(img, size)


def make_speaker_icon(color: str = "#E9FFDB", muted: bool = False, size: int = 18) -> ctk.CTkImage:
    img, draw, px = _new_canvas(size)
    w = max(2, round(1.7 * SCALE))
    # Speaker cone
    cone = [
        (px * 0.14, px * 0.38),
        (px * 0.30, px * 0.38),
        (px * 0.50, px * 0.20),
        (px * 0.50, px * 0.80),
        (px * 0.30, px * 0.62),
        (px * 0.14, px * 0.62),
    ]
    draw.polygon(cone, outline=color, width=w)
    if muted:
        draw.line((px * 0.64, px * 0.36, px * 0.88, px * 0.64), fill=color, width=w)
        draw.line((px * 0.88, px * 0.36, px * 0.64, px * 0.64), fill=color, width=w)
    else:
        draw.arc((px * 0.46, px * 0.30, px * 0.72, px * 0.70), start=-55, end=55, fill=color, width=w)
        draw.arc((px * 0.52, px * 0.18, px * 0.88, px * 0.82), start=-55, end=55, fill=color, width=w)
    return _finish(img, size)


def make_copy_icon(color: str = "#F4F7FB", size: int = 15) -> ctk.CTkImage:
    img, draw, px = _new_canvas(size)
    w = max(2, round(1.6 * SCALE))
    draw.rounded_rectangle(
        (px * 0.36, px * 0.36, px * 0.86, px * 0.86),
        radius=px * 0.08,
        outline=color,
        width=w,
    )
    draw.line((px * 0.20, px * 0.64, px * 0.16, px * 0.64), fill=color, width=w)
    draw.arc((px * 0.14, px * 0.14, px * 0.28, px * 0.28), 180, 270, fill=color, width=w)
    draw.line((px * 0.14, px * 0.21, px * 0.14, px * 0.62), fill=color, width=w)
    draw.line((px * 0.21, px * 0.14, px * 0.62, px * 0.14), fill=color, width=w)
    return _finish(img, size)


def make_check_icon(color: str = "#E9FFDB", size: int = 16) -> ctk.CTkImage:
    img, draw, px = _new_canvas(size)
    w = max(2, round(1.8 * SCALE))
    draw.line((px * 0.18, px * 0.52, px * 0.40, px * 0.74), fill=color, width=w)
    draw.line((px * 0.40, px * 0.74, px * 0.82, px * 0.26), fill=color, width=w)
    return _finish(img, size)


def make_refresh_icon(color: str = "#9AA8C7", size: int = 16) -> ctk.CTkImage:
    img, draw, px = _new_canvas(size)
    w = max(2, round(1.6 * SCALE))
    draw.arc((px * 0.16, px * 0.16, px * 0.84, px * 0.84), start=40, end=315, fill=color, width=w)
    # Arrowhead near top-right
    ax, ay = px * 0.76, px * 0.30
    draw.line((ax - px * 0.16, ay, ax, ay), fill=color, width=w)
    draw.line((ax, ay - px * 0.16, ax, ay), fill=color, width=w)
    return _finish(img, size)


def make_cable_icon(color: str = "#9AA8C7", size: int = 16) -> ctk.CTkImage:
    img, draw, px = _new_canvas(size)
    w = max(2, round(1.6 * SCALE))
    draw.rounded_rectangle(
        (px * 0.16, px * 0.24, px * 0.84, px * 0.76),
        radius=px * 0.12,
        outline=color,
        width=w,
    )
    draw.line((px * 0.36, px * 0.50, px * 0.64, px * 0.50), fill=color, width=w)
    draw.ellipse((px * 0.28, px * 0.42, px * 0.40, px * 0.58), fill=color)
    draw.ellipse((px * 0.60, px * 0.42, px * 0.72, px * 0.58), fill=color)
    return _finish(img, size)


def generate_app_ico(output_path: str) -> str:
    """Create a crisp Windows .ico file for the MobMic window titlebar."""
    sizes = [16, 32, 48, 64]
    images = []
    for s in sizes:
        px = s * 4
        img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle((0, 0, px - 1, px - 1), radius=px * 0.24, fill="#0B132B")
        draw.rounded_rectangle(
            (px * 0.04, px * 0.04, px * 0.96, px * 0.96),
            radius=px * 0.22,
            outline="#2B3759",
            width=max(2, px // 32),
        )
        w = max(2, round(px * 0.08))
        draw.rounded_rectangle(
            (px * 0.38, px * 0.18, px * 0.62, px * 0.56),
            radius=px * 0.12,
            fill="#E9FFDB",
        )
        draw.arc(
            (px * 0.26, px * 0.30, px * 0.74, px * 0.68),
            start=0,
            end=180,
            fill="#E9FFDB",
            width=w,
        )
        draw.line((px * 0.50, px * 0.68, px * 0.50, px * 0.83), fill="#E9FFDB", width=w)
        draw.line((px * 0.36, px * 0.83, px * 0.64, px * 0.83), fill="#E9FFDB", width=w)
        images.append(img.resize((s, s), Image.Resampling.LANCZOS))

    images[0].save(output_path, format="ICO", sizes=[(s, s) for s in sizes])
    return output_path
