"""Draw Portsmith's desktop icons: the P from the side panel, on a tile of the app's dark green glass.

    python tests/design-previews/app_icon.py

It needs Pillow and Google Chrome on a Mac. In install/ it writes the Mac picture and Portsmith.ico,
and with the app's images the large icon, which Linux also uses, and the browser tab's icon. The P's shape is the app's own logo file, and its
colours and lighting are the side panel's, from frontend/look/look-page-details.css. Nothing here
is needed to run, install or build Portsmith.
"""

import base64
import io
import math
from pathlib import Path
import struct
import subprocess
import tempfile

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
IMAGES = ROOT / "src/mission_control_next/frontend/images"
MARK = IMAGES / "portsmith-mark.png"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SIZE = 1024
# A Mac icon leaves a margin for its shadow, and the other systems fill more of the square. Where an
# icon is drawn very small, the P is larger and the fine lines are left out, so it can be read.
MAC = dict(tile=824, letter=0.655, fine=True, shadow=True)
OTHERS = dict(tile=968, letter=0.675, fine=True, shadow=False)
SMALL = dict(tile=1012, letter=0.78, fine=False, shadow=False)
ICO_SIZES = (16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 128, 192, 256)  # a self-test checks these


def outline(tile):
    """The rounded square Mac icons have: straight sides, and corners that ease into them.

    Each corner takes 34.2% of a side and follows a curve a little squarer than a circle's, so that
    halfway round it sits where a circle of Apple's 22.4% radius would.
    """
    half, middle, reach, power = tile / 2, SIZE / 2, tile * 0.342, 2 / 3.255
    points = []
    for right, down, start in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for step in range(91):
            angle = math.radians(start + step)
            x = middle + right * (half - reach) + reach * right * abs(math.cos(angle)) ** power
            y = middle + down * (half - reach) + reach * down * abs(math.sin(angle)) ** power
            points.append("%.2f %.2f" % (x, y))
    return "M" + "L".join(points) + "Z"


def letter():
    """The logo's shape with clean edges at a large size, cropped to the P, as a data address."""
    shape = Image.open(MARK).getchannel("A")
    shape = shape.crop(shape.getbbox())
    large = shape.resize((shape.width * 8, shape.height * 8), Image.LANCZOS).filter(ImageFilter.GaussianBlur(7))
    crisp = large.point(lambda value: max(0, min(255, int((value - 128) * 9 + 128))))
    picture = Image.new("RGBA", (crisp.width + 32, crisp.height + 32), (255, 255, 255, 0))
    white = Image.new("RGBA", crisp.size, (255, 255, 255, 255))
    white.putalpha(crisp)
    picture.paste(white, (16, 16))
    raw = io.BytesIO()
    picture.save(raw, "PNG")
    return "data:image/png;base64," + base64.b64encode(raw.getvalue()).decode(), picture.width / picture.height


def page(tile, letter_share, fine, shadow):
    """The icon as a page. Lengths come from the side panel, where the P is 36 pixels wide."""
    path, (mark, ratio) = outline(tile), letter()
    wide = tile * letter_share
    high, one = wide / ratio, wide / 36
    edge = tile / 824
    drop = "drop-shadow(0 14px 18px rgba(0,0,0,.38)) drop-shadow(0 3px 5px rgba(0,0,0,.3))" if shadow else "none"
    letter_light = (
        f"drop-shadow({-0.11 * one}px {-0.15 * one}px 0 rgba(226,255,243,.62)) "
        f"drop-shadow({0.2 * one}px {0.32 * one}px 0 rgba(2,34,24,.78)) "
        f"drop-shadow(0 0 {1.9 * one}px rgba(110,255,200,.30)) "
        f"drop-shadow(0 {1.0 * one}px {1.2 * one}px rgba(0,0,0,.55))"
        if fine
        else f"drop-shadow(0 {0.5 * one}px {0.5 * one}px rgba(0,0,0,.6))"
    )
    sheen = f'<path d="{path}" fill="url(#sheen)"/>' if fine else ""
    return f"""<!doctype html><meta charset="utf-8"><style>
html,body{{margin:0;background:transparent}} .icon{{position:relative;width:{SIZE}px;height:{SIZE}px;overflow:hidden}}
svg{{position:absolute;inset:0;filter:{drop}}}
.p{{position:absolute;width:{wide}px;height:{high}px;left:{(SIZE - wide) / 2}px;top:{(SIZE - high) / 2}px;filter:{letter_light}}}
.p i{{display:block;width:100%;height:100%;-webkit-mask:url({mark}) center/100% 100% no-repeat;mask:url({mark}) center/100% 100% no-repeat;
background:radial-gradient(120% 90% at 22% 18%,rgba(255,255,255,.95),rgba(255,255,255,0) 46%),
linear-gradient(150deg,rgb(214,255,238) 0%,rgb(134,232,194) 30%,rgb(72,194,151) 58%,rgb(40,140,108) 80%,rgb(132,236,198) 100%)}}
</style><div class="icon"><svg viewBox="0 0 {SIZE} {SIZE}"><defs>
<linearGradient id="glass" x1=".25" y1="0" x2=".7" y2="1"><stop offset="0" stop-color="#27473b"/><stop offset=".42" stop-color="#10231c"/><stop offset="1" stop-color="#050c0a"/></linearGradient>
<radialGradient id="glow" cx=".5" cy="1.06" r=".72"><stop offset="0" stop-color="#5ff0bb" stop-opacity=".40"/><stop offset=".5" stop-color="#2aa67d" stop-opacity=".13"/><stop offset="1" stop-color="#2aa67d" stop-opacity="0"/></radialGradient>
<radialGradient id="light" cx=".2" cy=".04" r=".7"><stop offset="0" stop-color="#e9fff6" stop-opacity=".34"/><stop offset="1" stop-color="#e9fff6" stop-opacity="0"/></radialGradient>
<linearGradient id="sheen" x1=".42" y1="0" x2=".58" y2="1"><stop offset="0" stop-color="#f1fff9" stop-opacity=".26"/><stop offset=".16" stop-color="#f1fff9" stop-opacity=".13"/><stop offset=".5" stop-color="#f1fff9" stop-opacity="0"/></linearGradient>
<radialGradient id="soft" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#8dffd3" stop-opacity=".16"/><stop offset="1" stop-color="#8dffd3" stop-opacity="0"/></radialGradient>
<linearGradient id="rim" x1=".1" y1="0" x2=".85" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".92"/><stop offset=".3" stop-color="#dffff1" stop-opacity=".30"/><stop offset=".62" stop-color="#bff5de" stop-opacity=".10"/><stop offset="1" stop-color="#8ff5cb" stop-opacity=".62"/></linearGradient>
<clipPath id="tile"><path d="{path}"/></clipPath></defs>
<g clip-path="url(#tile)"><path d="{path}" fill="url(#glass)"/><path d="{path}" fill="url(#glow)"/><path d="{path}" fill="url(#light)"/><path d="{path}" fill="url(#soft)"/>{sheen}
<path d="{path}" fill="none" stroke="rgba(0,0,0,.45)" stroke-width="{20 * edge}"/>
<path d="{path}" fill="none" stroke="url(#rim)" stroke-width="{(11 if fine else 26) * edge}"/></g></svg>
<div class="p"><i></i></div></div>"""


def draw(style):
    """Let Chrome draw one icon on a clear background."""
    with tempfile.TemporaryDirectory() as folder:
        html, shot = Path(folder) / "icon.html", Path(folder) / "icon.png"
        html.write_text(page(style["tile"], style["letter"], style["fine"], style["shadow"]), encoding="utf-8")
        subprocess.run(
            [
                CHROME,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--force-device-scale-factor=1",
                "--default-background-color=00000000",
                f"--user-data-dir={folder}/chrome",
                f"--window-size={SIZE},{SIZE}",
                f"--screenshot={shot}",
                html.as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=90,
        )
        return Image.open(shot).convert("RGBA").copy()


def windows_icon(pictures):
    """One Windows icon file holding every picture, smallest first."""
    raws = []
    for picture in pictures:
        raw = io.BytesIO()
        picture.save(raw, "PNG", optimize=True)
        raws.append(raw.getvalue())
    listing, offset = struct.pack("<HHH", 0, 1, len(raws)), 6 + 16 * len(raws)
    for picture, raw in zip(pictures, raws):
        side = picture.width % 256  # 256 is written as 0
        listing += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(raw), offset)
        offset += len(raw)
    return listing + b"".join(raws)


def main():
    """Write every icon file."""
    install = ROOT / "install"
    draw(MAC).save(install / "portsmith-icon-mac.png", optimize=True)
    large, small = draw(OTHERS), draw(SMALL)
    large.resize((512, 512), Image.LANCZOS).save(IMAGES / "portsmith-icon.png", optimize=True)
    small.resize((64, 64), Image.LANCZOS).save(IMAGES / "portsmith-tab.png", optimize=True)  # a tab is tiny
    pictures = [(small if size < 48 else large).resize((size, size), Image.LANCZOS) for size in ICO_SIZES]
    (install / "Portsmith.ico").write_bytes(windows_icon(pictures))
    print("wrote the Mac, Windows, Linux and browser tab icons")


if __name__ == "__main__":
    main()
