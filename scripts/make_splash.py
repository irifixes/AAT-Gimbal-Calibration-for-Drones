# SPDX-License-Identifier: GPL-3.0-or-later
"""Split the opening artwork into layers that the app can animate.

    python scripts/make_splash.py path/to/artwork.png

The artwork must be 1536 x 1024 with the same layout as the original. Needs
opencv-python-headless and numpy. Writes assets/splash/.
"""
import sys
from pathlib import Path

import cv2
import numpy as np

OUT = Path(__file__).resolve().parents[1] / "assets" / "splash"
W, H = 1536, 1024

# Outline of each layer, and how softly its edge fades into the background
LAYERS = {
    "logo": ([(500, 0), (1012, 0), (1012, 210), (500, 210)], 7),
    "gimbal": ([(590, 215), (640, 205), (860, 205), (915, 300), (915, 372), (1060, 400), (1075, 440), (1040, 478),
                (900, 494), (600, 494), (470, 478), (430, 440), (450, 400), (590, 372)], 9),
    "drone_left": ([(2, 240), (150, 190), (300, 184), (400, 178), (440, 220), (520, 226), (640, 250), (640, 272),
                    (555, 280), (550, 330), (515, 354), (485, 350), (478, 312), (425, 320), (395, 336), (300, 338),
                    (190, 342), (80, 360), (55, 350), (40, 300), (120, 280), (2, 272)], 5),
    "drone_right": ([(872, 248), (950, 232), (1050, 230), (1110, 215), (1140, 186), (1230, 186), (1385, 210), (1385, 226),
                     (1290, 232), (1290, 262), (1230, 280), (1400, 315), (1400, 335), (1330, 342), (1220, 344),
                     (1200, 362), (1040, 356), (1035, 318), (985, 312), (985, 296), (945, 290), (945, 262), (872, 262)], 5),
    "title": ([(285, 488), (1262, 488), (1262, 626), (285, 626)], 7),
}
ICON_EDGES = (225, 392, 594, 780, 964, 1165, 1325)


def soft_mask(points, feather):
    mask = np.zeros((H, W), np.float32)
    cv2.fillPoly(mask, [np.array(points)], 1.0)
    grown = cv2.dilate(mask, np.ones((3, 3)), iterations=1)
    return cv2.GaussianBlur(grown, (0, 0), feather)


def fill(image, hole):
    """Fill a hole with the smoothest surface that meets its edges."""
    grown = cv2.dilate(hole.astype(np.uint8), np.ones((9, 9)))
    result = None
    for scale in (32, 16, 8, 4):
        size = (W // scale, H // scale)
        inside = (cv2.resize(grown, size, interpolation=cv2.INTER_AREA) > 0) | \
                 (cv2.resize(grown.astype(np.float32), size, interpolation=cv2.INTER_AREA) > 0)
        known = cv2.resize(cv2.GaussianBlur(image, (0, 0), 2), size, interpolation=cv2.INTER_AREA).astype(np.float32)
        if result is None:
            result = np.full_like(known, known[~inside].mean(axis=0))
        else:
            result = cv2.resize(result, size, interpolation=cv2.INTER_LINEAR)
        for _ in range(1500):
            result = np.where(inside[..., None], cv2.blur(result, (3, 3)), known)
    smooth = cv2.resize(result, (W, H), interpolation=cv2.INTER_CUBIC)
    # A little noise hides banding in the dark gradients
    smooth += np.random.default_rng(1).normal(0, 1.1, (H, W, 1))
    edge = np.maximum(cv2.GaussianBlur(grown.astype(np.float32), (0, 0), 3), hole.astype(np.float32))[..., None]
    return np.clip(image * (1 - edge) + smooth * edge, 0, 255).astype(np.uint8)


def save_layer(name, image, mask):
    ys, xs = np.where(mask > 0.004)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    alpha = (np.clip(mask, 0, 1) * 255).astype(np.uint8)
    cv2.imwrite(str(OUT / f"{name}.png"), np.dstack([image, alpha])[y0:y1, x0:x1])
    print(f'    "{name}": ({x0}, {y0}),')


def box(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def main(source):
    OUT.mkdir(parents=True, exist_ok=True)
    art = cv2.imread(source)
    if art is None or art.shape[:2] != (H, W):
        raise SystemExit("The artwork must be a 1536 x 1024 picture.")

    # The bar and version pill stay, but what they say is drawn live
    art[702:750, 440:1099] = art[702:750, 980:1030].mean(axis=1, keepdims=True).astype(np.uint8)
    art[702:750, 422:439] = art[702:750, 1099:1116][:, ::-1]
    art[932:971, 694:840] = art[932:971, 682:694].mean(axis=1, keepdims=True).astype(np.uint8)

    masks = {name: soft_mask(*spec) for name, spec in LAYERS.items()}
    masks["panel"] = np.maximum(soft_mask(box(408, 690, 1130, 762), 5), soft_mask(box(652, 920, 880, 982), 5))
    for i, (a, b) in enumerate(zip(ICON_EDGES, ICON_EDGES[1:])):
        masks[f"icon{i}"] = soft_mask(box(a + (12 if i else 0), 776, b + (4 if i < 5 else 0), 902), 4)
    hole = soft_mask(box(530, 640, 1005, 696), 2) > 0.05
    for mask in masks.values():
        hole |= mask > 0.02
    cv2.imwrite(str(OUT / "background.jpg"), fill(art, hole), [cv2.IMWRITE_JPEG_QUALITY, 92])
    for name, mask in masks.items():
        save_layer(name, art, mask)


if __name__ == "__main__":
    main(sys.argv[1])
