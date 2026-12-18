"""Build the hand-drawn room assets used by the home screen.

Sources (art/src, generated with ChatGPT image generation, see README):
  room_cutout.png  objects + floor, wall and window glass transparent (top layer)
  room_night.png   same room with the dark wall (wall layer at night)
  note_*.png       empty sticky notes

Outputs (static/img):
  room.png, wall_night.png, wall_day.png   1024x500, scene canvas
  note_<color>.png                         cropped sticky notes

Scene canvas = source rows 0..900, padded 86 px left/right by mirroring the clean edge strips,
so it fills the 1024x500 home area. The SVG uses viewBox "-86 0 1844 900" = source pixel coords.

Run:  python3 tools/build_room.py   (needs pillow, numpy, opencv-python-headless)
"""
import os

import cv2
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC, OUT = os.path.join(ROOT, 'art', 'src'), os.path.join(ROOT, 'static', 'img')
CROP_H, PAD, OUT_W, OUT_H = 900, 86, 1024, 500
CLOCK = (540, 180)          # wall clock centre (source px)
CAL = (668, 140, 998, 382)  # calendar paper box


def load(name):
    return np.asarray(Image.open(os.path.join(SRC, name)).convert('RGBA')).copy()


def inpaint(rgba, mask, radius=5):
    rgb = np.ascontiguousarray(rgba[..., :3])
    out = cv2.inpaint(rgb, mask.astype(np.uint8) * 255, radius, cv2.INPAINT_TELEA)
    rgba[..., :3] = out
    return rgba


def hsv(rgba):
    return cv2.cvtColor(np.ascontiguousarray(rgba[..., :3]), cv2.COLOR_RGB2HSV).astype(int)


def disk(shape, c, r):
    yy, xx = np.ogrid[:shape[0], :shape[1]]
    return (xx - c[0]) ** 2 + (yy - c[1]) ** 2 <= r * r


def dilate(m, k):
    return cv2.dilate(m.astype(np.uint8), np.ones((k, k), np.uint8)) > 0


def erase_clock_hands(img):
    h = hsv(img)
    orange = (h[..., 0] >= 5) & (h[..., 0] <= 25) & (h[..., 1] > 120) & (h[..., 2] > 120)
    m = dilate(orange & disk(img.shape, CLOCK, 66), 11)
    m |= disk(img.shape, CLOCK, 16)  # hub and its outline
    return inpaint(img, m & disk(img.shape, CLOCK, 70), 6)


def erase_calendar_grid(img):
    x0, y0, x1, y1 = CAL
    box = np.zeros(img.shape[:2], bool)
    box[y0:y1, x0:x1] = True
    rgb = img[..., :3].astype(int)
    lum = rgb.mean(axis=2)
    paper = np.median(rgb[y0 + 5:y0 + 30, x0 + 10:x0 + 60].reshape(-1, 3), axis=0)
    dist = np.abs(rgb - paper).sum(axis=2)
    lines = box & (dist > 55) & (lum > 70)  # brown grid strokes, not the black outline
    return inpaint(img, dilate(lines, 5), 4)


def erase_alarm_rays(img):
    h = hsv(img)
    yellow = (h[..., 0] >= 15) & (h[..., 0] <= 35) & (h[..., 1] > 90) & (h[..., 2] > 150)
    box = np.zeros(img.shape[:2], bool)
    box[460:520, 330:450] = True
    return inpaint(img, dilate(yellow & box, 7), 6)


def day_wall(night):
    """Recolour the dark plank wall to the light cream of the day reference, keeping the grain."""
    rgb = night[..., :3].astype(float)
    lum = rgb @ np.array([0.299, 0.587, 0.114])
    lo, hi = np.percentile(lum, 3), np.percentile(lum, 97)
    t = np.clip((lum - lo) / (hi - lo), 0, 1)[..., None] ** 0.8
    line, base = np.array([214, 184, 146.0]), np.array([252, 241, 220.0])
    out = night.copy()
    out[..., :3] = (line + (base - line) * t).astype(np.uint8)
    return out


def pad_and_crop(img):
    """Rows 0..CROP_H, mirror the clean 60-px edge strips outward by PAD on each side."""
    img = img[:CROP_H]
    w = img.shape[1]
    idx = np.arange(1, PAD + 1) - 1
    idx = np.where(idx % 120 < 60, idx % 120, 119 - idx % 120)
    left = img[:, idx[::-1]]
    right = img[:, (w - 60) + (59 - idx)]
    return np.concatenate([left, img, right], axis=1)


def save(arr, name, size=(OUT_W, OUT_H)):
    im = Image.fromarray(arr, 'RGBA').resize(size, Image.LANCZOS)
    im.save(os.path.join(OUT, name), optimize=True)
    print('wrote', name, im.size)


def notes():
    for c in ('green', 'pink', 'blue', 'yellow'):
        im = Image.open(os.path.join(SRC, f'note_{c}.png')).convert('RGBA')
        a = np.asarray(im)[..., 3]
        ys, xs = np.where(a > 20)
        im = im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
        im.thumbnail((240, 240), Image.LANCZOS)
        im.save(os.path.join(OUT, f'note_{c}.png'), optimize=True)
        print('wrote', f'note_{c}.png', im.size)


def main():
    os.makedirs(OUT, exist_ok=True)
    top = erase_calendar_grid(erase_clock_hands(load('room_cutout.png')))
    night = erase_alarm_rays(load('room_night.png'))
    night[..., 3] = 255
    save(pad_and_crop(top), 'room.png')
    save(pad_and_crop(night), 'wall_night.png')
    save(pad_and_crop(day_wall(night)), 'wall_day.png')
    notes()


if __name__ == '__main__':
    main()
