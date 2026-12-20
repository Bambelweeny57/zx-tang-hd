"""Draws docs/banner.png (1280 x 440) for the README, from docs/splash.png
(run tools/render_splash.py first).

Needs Pillow, which isn't in PlatformIO's Python: install it into a scratch
folder and put that on PYTHONPATH, e.g.

    python -m pip install --target <scratch>/pylib Pillow
    PYTHONPATH=<scratch>/pylib python tools/make_banner.py

Uses the Windows fonts Segoe UI and Consolas.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
FONTS = Path("C:/Windows/Fonts")

W, H = 1280, 440
BG = (16, 18, 27)
TITLE = (245, 245, 250)
SUB = (170, 180, 200)
STRIPES = [(255, 26, 26), (255, 216, 0), (26, 216, 26), (0, 200, 232)]

FEATURES = [
    ("HDMI out", "720 x 576 at 50 Hz, from the Spectrum's own bus"),
    ("ULAplus", "64 colours from a 256-colour palette"),
    ("Hi-def graphics", "better art and colour for existing games"),
    ("Tang Nano 9K", "on the expansion port, 74LVC245 level shifting"),
]


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


def tint(colour, amount=0.35):
    """The colour moved towards white, for small text on the dark background."""
    return tuple(round(c + (255 - c) * amount) for c in colour)


def stripes(draw, x, y, height, width=16, gap=0, slant=None):
    """The four Spectrum stripes as slanted bands, bottom-left at (x, y + height)."""
    slant = height if slant is None else slant
    for i, colour in enumerate(STRIPES):
        x0 = x + i * (width + gap)
        draw.polygon([(x0, y + height), (x0 + width, y + height),
                      (x0 + width + slant, y), (x0 + slant, y)], fill=colour)


def main():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # Title, with the stripes after it like the Spectrum's own logo
    f_title = font("segoeuib.ttf", 84)
    d.text((40, 12), "ZX-Tang-HD", font=f_title, fill=TITLE)
    right = d.textbbox((40, 12), "ZX-Tang-HD", font=f_title)[2]
    stripes(d, right + 24, 42, 58, width=14)

    d.text((42, 116), "HDMI video and ULAplus colour for the ZX Spectrum,",
           font=font("segoeui.ttf", 26), fill=SUB)
    d.text((42, 150), "from a Tang Nano 9K FPGA on the expansion port",
           font=font("segoeui.ttf", 26), fill=SUB)

    # Feature list, one stripe colour each
    f_name = font("segoeuib.ttf", 22)
    f_desc = font("consola.ttf", 17)
    for i, ((name, desc), colour) in enumerate(zip(FEATURES, STRIPES)):
        y = 204 + i * 56
        d.rectangle((40, y + 4, 46, y + 42), fill=colour)
        d.text((60, y), name, font=f_name, fill=TITLE)
        d.text((60, y + 29), desc, font=f_desc, fill=tint(colour))

    # The real splash screen (simulated from the HDL), as if on a TV
    shot = Image.open(DOCS / "splash.png").convert("RGB")
    sw = 440
    sh = shot.height * sw // shot.width
    shot = shot.resize((sw, sh), Image.LANCZOS)
    sx, sy = W - sw - 60, (H - sh) // 2
    d.rounded_rectangle((sx - 12, sy - 12, sx + sw + 12, sy + sh + 12), radius=14,
                        fill=(36, 38, 48), outline=(70, 74, 90), width=2)
    img.paste(shot, (sx, sy))

    out = DOCS / "banner.png"
    img.save(out, optimize=True)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
