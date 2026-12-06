"""Facundo's logo: his silhouette cut out of the portrait, with an ink outline (no circle).

    python web/scripts/make-logo.py            # writes public/brand/facundo-badge*.webp + favicon
    python web/scripts/make-logo.py --preview DIR   # also writes previews on light/dark surfaces

The portrait has a flat pink background. Pink-ish pixels connected to the image border are
background (flood fill, so pink tones inside the face survive); the rest is Facundo. The bust is
closed at the bottom by a soft curve so the head, not the shoulders, fills the logo.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

WEB = Path(__file__).resolve().parents[1]
SRC = WEB / "public/brand/facundo-portrait.webp"
OUT = WEB / "public/brand"
INK = (27, 23, 20)
PAPER = (251, 246, 232)  # sticker edge: keeps the ink line visible on dark surfaces


def silhouette(rgb: np.ndarray) -> np.ndarray:
    h, w, _ = rgb.shape
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]]).astype(float)
    bg = np.median(border, axis=0)
    dist = np.sqrt(((rgb.astype(float) - bg) ** 2).sum(axis=2))
    pinkish = ndi.median_filter(dist, size=5) < 60
    labels, _ = ndi.label(pinkish)
    edge = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    background = np.isin(labels, edge[edge > 0])
    subject = ~background
    subject = ndi.binary_opening(subject, iterations=2)
    subject = ndi.binary_fill_holes(subject)
    labels, n = ndi.label(subject)
    if n > 1:
        sizes = ndi.sum(subject, labels, range(1, n + 1))
        subject = labels == (1 + int(np.argmax(sizes)))
    return subject


def bust(mask: np.ndarray, cx: float, cy: float, rx: float, ry: float) -> np.ndarray:
    """Keep the silhouette inside an ellipse (only its lower half really cuts: the shoulders)."""
    h, w = mask.shape
    yy, xx = np.mgrid[0:h, 0:w]
    inside = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1
    return mask & inside


def render(rgb: np.ndarray, mask: np.ndarray, size: int, outline_frac: float, paper_frac: float) -> Image.Image:
    """Square transparent image: Facundo + ink outline, centered, rendered at 4x then downsampled."""
    ys, xs = np.nonzero(mask)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    side = max(y1 - y0, x1 - x0)
    outline = int(round(side * outline_frac))
    paper = int(round(side * paper_frac))
    pad = outline + paper + 2
    canvas = side + 2 * pad
    cy, cx = (y0 + y1) / 2, (x0 + x1) / 2
    top, left = int(round(cy - canvas / 2)), int(round(cx - canvas / 2))

    def crop(a: np.ndarray, fill) -> np.ndarray:
        out = np.full((canvas, canvas) + a.shape[2:], fill, dtype=a.dtype)
        sy0, sx0 = max(top, 0), max(left, 0)
        sy1, sx1 = min(top + canvas, a.shape[0]), min(left + canvas, a.shape[1])
        out[sy0 - top : sy1 - top, sx0 - left : sx1 - left] = a[sy0:sy1, sx0:sx1]
        return out

    m = crop(mask, False)
    img = crop(rgb, 0)
    dist = ndi.distance_transform_edt(~m)

    rgba = np.zeros((canvas, canvas, 4), dtype=np.uint8)
    rgba[dist <= outline + paper] = (*PAPER, 255)
    rgba[dist <= outline] = (*INK, 255)
    rgba[m, :3] = img[m]
    rgba[m, 3] = 255
    big = Image.fromarray(rgba, "RGBA")
    return big.resize((size, size), Image.LANCZOS)


def main() -> None:
    preview = Path(sys.argv[sys.argv.index("--preview") + 1]) if "--preview" in sys.argv else None
    rgb = np.array(Image.open(SRC).convert("RGB"))
    sil = silhouette(rgb)

    # Large: head, neck and the top of the suit. Small: the head fills the frame.
    large = bust(sil, cx=410, cy=330, rx=330, ry=345)
    small = bust(sil, cx=405, cy=330, rx=300, ry=300)

    up = 4
    big_rgb = np.array(Image.fromarray(rgb).resize((800 * up, 800 * up), Image.LANCZOS))

    def scaled(mask: np.ndarray) -> np.ndarray:
        return np.array(Image.fromarray(mask.astype(np.uint8) * 255).resize((800 * up, 800 * up), Image.BILINEAR)) > 127

    lg = render(big_rgb, scaled(large), 512, outline_frac=0.032, paper_frac=0.022)
    sm = render(big_rgb, scaled(small), 128, outline_frac=0.05, paper_frac=0.03)
    lg.save(OUT / "facundo-badge.webp", quality=92, method=6)
    sm.save(OUT / "facundo-badge-sm.webp", quality=95, method=6)
    sm.resize((64, 64), Image.LANCZOS).save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])

    if preview:
        preview.mkdir(parents=True, exist_ok=True)
        for name, bg in (("light", (244, 236, 220)), ("dark", (35, 33, 52))):
            sheet = Image.new("RGB", (760, 300), bg)
            sheet.paste(lg.resize((256, 256), Image.LANCZOS), (20, 22), lg.resize((256, 256), Image.LANCZOS))
            x = 300
            for s in (96, 56, 40, 32, 24):
                src = sm if s <= 56 else lg
                im = src.resize((s, s), Image.LANCZOS)
                sheet.paste(im, (x, 150 - s // 2), im)
                x += s + 30
            sheet.save(preview / f"logo-{name}.png")
    print("ok")


if __name__ == "__main__":
    main()
