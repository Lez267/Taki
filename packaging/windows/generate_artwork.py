"""Render original Taki Chrome Star + Plasma Orbit installer artwork using Pillow.

The asymmetric 5-point chrome star and tilted plasma orbit mirror assets/taki-star.js.
Use --font to reproduce typography with a supplied sans font; no font is bundled.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parent / "artwork"
OBSIDIAN = (13, 13, 18)
OBSIDIAN_CARD = (18, 18, 25)
CHROME_HI = (242, 245, 250)
CHROME_MID = (190, 198, 212)
CHROME_LOW = (108, 116, 134)
PLASMA = (168, 85, 247)
PLASMA_HI = (216, 180, 254)
PAPER = (245, 243, 250)
MUTED = (165, 160, 184)

STAR_OUTER = [(100, 20), (115, 72), (178, 56), (127, 104), (140, 152), (96, 125), (40, 178), (70, 113), (33, 88), (81, 78)]
STAR_TRENCH = [(100, 36), (111, 77), (161, 65), (121, 103), (131, 140), (97, 119), (54, 160), (76, 110), (47, 91), (84, 83)]
STAR_CORE = [(100, 49), (109, 81), (146, 72), (116, 102), (124, 130), (97, 114), (66, 143), (81, 107), (59, 93), (87, 87)]
STAR_SPEC = [(100, 56), (106, 83), (136, 76), (112, 99), (100, 104), (83, 103), (68, 94), (89, 89)]


def font_path(argument):
    choices = [
        argument,
        "/usr/share/fonts/julietaula-montserrat-fonts/Montserrat-Regular.otf",
        "C:/Windows/Fonts/segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
    ]
    for choice in choices:
        if choice and Path(choice).is_file():
            return choice
    raise RuntimeError("Supply a sans font file with --font")


def _render_ellipse_half(w: int, h: int, cx: float, cy: float, scale: float, *, front: bool, ring_w: int) -> Image.Image:
    """Render one smooth half of the tilted orbital plasma ellipse via supersampled ellipse + bicubic rotate."""
    side = int(round(max(w, h) * 1.15))
    ss = 2
    s_side = side * ss
    mid = s_side // 2
    rx, ry = int(round(76.0 * scale * ss)), int(round(27.0 * scale * ss))
    sw = max(2, ring_w * ss)
    glow_w = max(4, int(sw * 1.85))

    # Glow pass
    gl = Image.new("RGBA", (s_side, s_side), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gl)
    gd.ellipse((mid - rx, mid - ry, mid + rx, mid + ry), outline=(*PLASMA, 205), width=glow_w)
    gl = gl.filter(ImageFilter.GaussianBlur(radius=max(2.0, 4.6 * scale * ss)))

    # Crisp opaque core pass
    cr = Image.new("RGBA", (s_side, s_side), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cr)
    cd.ellipse((mid - rx, mid - ry, mid + rx, mid + ry), outline=(*PLASMA, 255), width=sw)
    if front:
        # Silky white-lavender comet sweep along front half (degrees 38..116 in PIL: 0=right, 90=bottom)
        cd.arc((mid - rx, mid - ry, mid + rx, mid + ry), start=36, end=112, fill=(250, 245, 255, 255), width=max(2, int(sw * 0.48)))

    combined = Image.alpha_composite(gl, cr)
    # Mask strictly to y < mid (back) or y >= mid (front)
    mask = Image.new("L", (s_side, s_side), 0)
    md = ImageDraw.Draw(mask)
    if front:
        md.rectangle((0, mid, s_side, s_side), fill=255)
    else:
        md.rectangle((0, 0, s_side, mid), fill=255)
    zero = Image.new("RGBA", (s_side, s_side), (0, 0, 0, 0))
    half = Image.composite(combined, zero, mask)
    rotated = half.rotate(35.0, resample=Image.Resampling.BICUBIC)
    down = rotated.resize((side, side), Image.Resampling.LANCZOS)

    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ocx, ocy = int(round(cx - side / 2)), int(round(cy - 4.0 * scale - side / 2))
    out.alpha_composite(down, (ocx, ocy))
    return out


def _scale_poly(poly, cx: float, cy: float, scale: float):
    return [(cx + (x - 100.0) * scale, cy + (y - 100.0) * scale) for x, y in poly]


def draw_chrome_star(image: Image.Image, center: tuple[float, float], scale: float):
    """Draw the Liquid Chrome Star + Tilted Violet Plasma Orbit cleanly with supersampled glow."""
    w, h = image.size
    cx, cy = center
    ring_w = max(2, int(round(6.6 * scale)))

    # 1. Soft ambient purple aura behind the star
    aura = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ad = ImageDraw.Draw(aura)
    r_aura = 74.0 * scale
    ad.ellipse((cx - r_aura, cy - r_aura, cx + r_aura, cy + r_aura), fill=(*PLASMA, 74))
    aura = aura.filter(ImageFilter.GaussianBlur(radius=max(2.0, 22.0 * scale)))
    image.alpha_composite(aura)

    # 2. Back half of orbital plasma ring (strictly behind star, razor-smooth!)
    image.alpha_composite(_render_ellipse_half(w, h, cx, cy, scale, front=False, ring_w=ring_w))

    # 3. Chrome Star (outer metallic frame + obsidian trench + glossy solid core + specular crest)
    sd = ImageDraw.Draw(image)
    sd.polygon(_scale_poly(STAR_OUTER, cx, cy, scale), fill=CHROME_MID, outline=CHROME_HI)
    sd.polygon(_scale_poly(STAR_TRENCH, cx, cy, scale), fill=(*OBSIDIAN, 255), outline=CHROME_LOW)
    sd.polygon(_scale_poly(STAR_CORE, cx, cy, scale), fill=CHROME_HI, outline=CHROME_MID)
    sd.polygon(_scale_poly(STAR_SPEC, cx, cy, scale), fill=(255, 255, 255, 220))

    # 4. Front half of orbital plasma ring (100% opaque glossy core + soft neon glow, razor-smooth!)
    image.alpha_composite(_render_ellipse_half(w, h, cx, cy, scale, front=True, ring_w=ring_w))


def icon():
    canvas = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((24, 24, 1000, 1000), radius=256, fill=(*OBSIDIAN_CARD, 255))
    draw.rounded_rectangle((26, 26, 998, 998), radius=254, outline=(*PLASMA, 115), width=6)
    draw_chrome_star(canvas, (512, 516), 4.25)
    return canvas


def _star_svg_markup(uid: str = "ico") -> str:
    outer = " ".join(f"{x},{y}" for x, y in STAR_OUTER)
    trench = " ".join(f"{x},{y}" for x, y in STAR_TRENCH)
    core = " ".join(f"{x},{y}" for x, y in STAR_CORE)
    spec = " ".join(f"{x},{y}" for x, y in STAR_SPEC)
    return (
        f'<defs>'
        f'<linearGradient id="{uid}-ch" x1="12%" y1="6%" x2="88%" y2="94%">'
        f'<stop offset="0%" stop-color="#ffffff"/><stop offset="28%" stop-color="#d4d8e2"/>'
        f'<stop offset="54%" stop-color="#6b7280"/><stop offset="78%" stop-color="#e5e7eb"/><stop offset="100%" stop-color="#ffffff"/>'
        f'</linearGradient>'
        f'<radialGradient id="{uid}-core" cx="42%" cy="34%" r="64%">'
        f'<stop offset="0%" stop-color="#ffffff"/><stop offset="48%" stop-color="#cbd2df"/><stop offset="100%" stop-color="#5c6375"/>'
        f'</radialGradient>'
        f'<linearGradient id="{uid}-orb" x1="0" y1="-32" x2="0" y2="32" gradientUnits="userSpaceOnUse">'
        f'<stop offset="0%" stop-color="#a855f7" stop-opacity="0.82"/><stop offset="50%" stop-color="#a855f7"/><stop offset="100%" stop-color="#d8b4fe"/>'
        f'</linearGradient>'
        f'<mask id="{uid}-mb" maskUnits="userSpaceOnUse" x="-140" y="-120" width="280" height="240">'
        f'<rect x="-140" y="-120" width="280" height="240" fill="black"/><rect x="-140" y="-120" width="280" height="120" fill="white"/>'
        f'</mask>'
        f'<mask id="{uid}-mf" maskUnits="userSpaceOnUse" x="-140" y="-120" width="280" height="240">'
        f'<rect x="-140" y="-120" width="280" height="240" fill="black"/><rect x="-140" y="0" width="280" height="120" fill="white"/>'
        f'</mask>'
        f'</defs>'
        f'<g transform="translate(100 96) rotate(-35)" mask="url(#{uid}-mb)">'
        f'<path d="M76,0 A76,27 0 1,1 -76,0 A76,27 0 1,1 76,0 Z" fill="none" stroke="url(#{uid}-orb)" stroke-width="7.2"/>'
        f'</g>'
        f'<polygon points="{outer}" fill="url(#{uid}-ch)" stroke="#ffffff" stroke-width="1.3"/>'
        f'<polygon points="{trench}" fill="#0a0a0d"/>'
        f'<polygon points="{core}" fill="url(#{uid}-core)"/>'
        f'<polygon points="{spec}" fill="#ffffff" opacity="0.55"/>'
        f'<g transform="translate(100 96) rotate(-35)" mask="url(#{uid}-mf)">'
        f'<path d="M76,0 A76,27 0 1,1 -76,0 A76,27 0 1,1 76,0 Z" fill="none" stroke="url(#{uid}-orb)" stroke-width="7.2"/>'
        f'</g>'
    )


def render(font):
    OUT.mkdir(exist_ok=True)

    def f(size):
        return ImageFont.truetype(font, size)

    side = Image.new("RGBA", (984, 1884), (*OBSIDIAN, 255))
    d = ImageDraw.Draw(side)
    for radius in (262, 348, 435, 522, 609):
        d.ellipse((492 - radius, 790 - radius, 492 + radius, 790 + radius), outline=(42, 36, 62, 255), width=2)
    d.arc((-117, 181, 1101, 1399), 205, 265, fill=(*PLASMA, 190), width=3)
    d.ellipse((141, 1262, 155, 1276), fill=(*PLASMA_HI, 255))
    d.text((86, 89), "TAKI", font=f(45), fill=PAPER, spacing=6)
    d.text((89, 161), "TU ASISTENTE PERSONAL", font=f(19), fill=MUTED)
    draw_chrome_star(side, (492, 790), 3.6)
    d.line((89, 1400, 895, 1400), fill=(58, 48, 84, 255), width=2)
    d.text((86, 1463), "Un poco más", font=f(62), fill=PAPER)
    d.text((86, 1548), "de calma.", font=f(62), fill=PAPER)
    d.text((89, 1696), "ESCRITORIO  /  ISLA  /  VOZ", font=f(24), fill=PLASMA_HI)
    side_rgb = side.convert("RGB")
    side_rgb.save(OUT / "wizard.png")
    side_rgb.save(OUT / "wizard.bmp")

    appicon = icon()
    appicon.save(OUT / "taki.png")
    appicon.save(OUT / "taki.ico", sizes=[(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256)])

    small = Image.new("RGBA", (256, 256), (*OBSIDIAN_CARD, 255))
    draw_chrome_star(small, (128, 128), 1.15)
    small_rgb = small.convert("RGB")
    small_rgb.save(OUT / "wizard-small.png")
    small_rgb.save(OUT / "wizard-small.bmp")

    preview = Image.new("RGB", (1440, 1080), PAPER)
    p = ImageDraw.Draw(preview)
    p.text((58, 43), "Taki / Windows", font=f(40), fill=OBSIDIAN)
    p.text((60, 106), "Arte original del instalador · Estrella Cromo + Órbita Plasma", font=f(20), fill=(92, 86, 114))
    preview.paste(side_rgb.resize((410, 785), Image.Resampling.LANCZOS), (60, 205))
    preview_icon = appicon.resize((300, 300), Image.Resampling.LANCZOS)
    preview.paste(preview_icon, (580, 225), preview_icon)
    p.text((940, 244), "Estrella Cromo", font=f(27), fill=OBSIDIAN)
    p.text((940, 292), "Icono multirresolución", font=f(18), fill=(92, 86, 114))
    p.text((940, 327), "16 a 256 px", font=f(18), fill=(92, 86, 114))
    preview.paste(small_rgb.resize((140, 140)), (580, 620))
    p.text((760, 638), "Marca para encabezados", font=f(25), fill=OBSIDIAN)
    p.text((760, 686), "Obsidiana + cromo + plasma", font=f(19), fill=(92, 86, 114))
    for index, (name, color) in enumerate((("#0D0D12", OBSIDIAN), ("#A855F7", PLASMA), ("#F2F5FA", CHROME_HI))):
        x = 580 + index * 248
        p.rounded_rectangle((x, 846, x + 204, 918), radius=12, fill=color, outline=(190, 186, 205), width=1)
        p.text((x, 936), name, font=f(19), fill=OBSIDIAN)
    preview.save(OUT / "artwork-preview.png")

    (OUT / "taki.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">'
        f'<rect x="24" y="24" width="976" height="976" rx="256" fill="#121219" stroke="#a855f7" stroke-opacity="0.45" stroke-width="6"/>'
        f'<g transform="translate(512 512) scale(4.25) translate(-100 -100)">{_star_svg_markup("ico")}</g>'
        f'</svg>\n',
        encoding="utf-8",
    )
    rings = "".join(
        f'<circle cx="492" cy="790" r="{r}" fill="none" stroke="#2a243e" stroke-width="2"/>'
        for r in (262, 348, 435, 522, 609)
    )
    (OUT / "wizard.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="984" height="1884" viewBox="0 0 984 1884">'
        f'<rect width="984" height="1884" fill="#0d0d12"/>{rings}'
        f'<g fill="#f5f3fa" font-family="Montserrat,Segoe UI,sans-serif">'
        f'<text x="86" y="133" font-size="45">TAKI</text>'
        f'<text x="89" y="184" font-size="19" fill="#a5a0b8">TU ASISTENTE PERSONAL</text>'
        f'<text x="86" y="1525" font-size="62">Un poco más</text>'
        f'<text x="86" y="1610" font-size="62">de calma.</text>'
        f'<text x="89" y="1720" font-size="24" fill="#d8b4fe">ESCRITORIO / ISLA / VOZ</text></g>'
        f'<g transform="translate(492 790) scale(3.6) translate(-100 -100)">{_star_svg_markup("wiz")}</g>'
        f'<path d="M89 1400H895" stroke="#3a3054" stroke-width="2"/></svg>\n',
        encoding="utf-8",
    )
    print(f"Rendered original artwork: {OUT}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font")
    render(font_path(parser.parse_args().font))
