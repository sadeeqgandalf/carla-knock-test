#!/usr/bin/env python3
"""Turn a recorded drive into a film with the laser dots drawn on it.

    tools/film.py --drive DIR/ClearNoon--086kmh_sync --show stacked --out docs/film/speed.mp4

--show stacked puts two versions in one film: as recorded on top, corrected for the car's motion below. The page
shows one or the other on each side of a handle, and one file keeps the two in step. --show beside puts them next
to each other, which suits a close-up (--crop) for the README. A name ending in .gif makes a GIF.

Needs numpy, pillow and imageio-ffmpeg.
"""
import argparse
import subprocess
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

STOPS = np.array([[255, 120, 70], [255, 200, 70], [150, 230, 110], [70, 200, 220], [90, 110, 255]], float)  # near to far
TURN_S = 0.1


def key_values(path):
    out = {}
    for line in Path(path).read_text().splitlines():
        k, _, v = line.partition(":")
        try:
            out[k] = np.array([float(x) for x in v.split()])
        except ValueError:
            pass
    return out


class Projector:
    def __init__(self, date_dir):
        velo, cam = key_values(date_dir / "calib_velo_to_cam.txt"), key_values(date_dir / "calib_cam_to_cam.txt")
        T = np.eye(4)
        T[:3, :3], T[:3, 3] = velo["R"].reshape(3, 3), velo["T"]
        rect = np.eye(4)
        rect[:3, :3] = cam["R_rect_00"].reshape(3, 3)
        self.M = cam["P_rect_02"].reshape(3, 4) @ rect @ T

    def __call__(self, points):
        uvw = points @ self.M[:, :3].T + self.M[:, 3]
        uvw = uvw[keep := uvw[:, 2] > 1.0]
        return uvw[:, :2] / uvw[:, 2:], keep


def corrected(points, motion):
    """The same correction as cdm --sweep cw: where each point was at the moment of the photo."""
    t = -np.arctan2(points[:, 1], points[:, 0]) * TURN_S / (2 * np.pi)
    c, s = np.cos(motion[19] * t), np.sin(motion[19] * t)
    x, y, z = points.T
    return np.stack([c * x - s * y + motion[8] * t, s * x + c * y + motion[9] * t, z + motion[10] * t], 1)


def colours(points):
    t = np.clip(np.log(np.maximum(np.linalg.norm(points, axis=1), 1) / 4) / np.log(70 / 4), 0, 1) * (len(STOPS) - 1)
    k = np.minimum(t.astype(int), len(STOPS) - 2)
    return STOPS[k] + (STOPS[k + 1] - STOPS[k]) * (t - k)[:, None]


def draw(photo, uv, rgb, scale, dot):
    """Dots drawn far to near, so that the near ones stay on top."""
    out = photo.copy()
    h, w, _ = out.shape
    left, top = np.rint((uv + 0.5) * scale - dot / 2).astype(int).T
    ok = (left >= 0) & (top >= 0) & (left < w - dot) & (top < h - dot)
    for dy in range(dot):
        for dx in range(dot):
            out[top[ok] + dy, left[ok] + dx] = rgb[ok]
    return out


def frames(a):
    project = Projector(a.drive.parent)
    photos = sorted((a.drive / "image_02/data").glob("*.png"))[a.first:a.last:a.every]
    left, top, width, height = map(int, a.crop.split(",")) if a.crop else (0, 0, *Image.open(photos[0]).size)
    w, h = (int(round(v * a.scale / 2)) * 2 for v in (width, height))
    for path in photos:
        image = Image.open(path).convert("RGB").crop((left, top, left + width, top + height))
        photo = (np.asarray(image.resize((w, h), Image.LANCZOS)) * a.dim).astype(np.uint8)
        points = np.fromfile(a.drive / "velodyne_points/data" / f"{path.stem}.bin", np.float32).reshape(-1, 4)[:, :3].astype(float)
        points = points[points[:, 2] > a.above]
        points = points[np.argsort(-np.linalg.norm(points, axis=1))]
        motion = np.array([float(v) for v in (a.drive / "oxts/data" / f"{path.stem}.txt").read_text().split()])
        versions = []
        for cloud in {"recorded": [points], "corrected": [corrected(points, motion)]}.get(a.show, [points, corrected(points, motion)]):
            uv, keep = project(cloud)
            versions.append(draw(photo, uv - (left, top), colours(cloud[keep]).astype(np.uint8), a.scale, a.dot))
        if a.show == "beside":
            versions.insert(1, np.full((h, 8, 3), 15, np.uint8))
        yield np.concatenate(versions, axis=1 if a.show == "beside" else 0)


def encode(images, out, fps, crf):
    how = ["-vf", "split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle"] if out.suffix == ".gif" else \
          ["-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    out.parent.mkdir(parents=True, exist_ok=True)
    pipe = None
    for n, image in enumerate(images):
        if pipe is None:
            h, w, _ = image.shape
            pipe = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
                                     "-i", "-", *how, str(out)], stdin=subprocess.PIPE)
        pipe.stdin.write(image.tobytes())
    pipe.stdin.close()
    if pipe.wait():
        raise SystemExit("ffmpeg failed")
    print(f"{out}: {n + 1} frames, {w}x{h}, {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--drive", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--show", choices=["recorded", "corrected", "stacked", "beside"], default="recorded")
    ap.add_argument("--crop", help="part of the photo to show: left,top,width,height in pixels")
    ap.add_argument("--fps", type=float, default=24)
    ap.add_argument("--scale", type=float, default=4 / 3)
    ap.add_argument("--dot", type=int, default=2)
    ap.add_argument("--dim", type=float, default=0.8, help="darken the photo so that the dots stand out")
    ap.add_argument("--above", type=float, default=-1.55, help="leave out dots lower than this, in metres from the lidar: the road adds nothing to see")
    ap.add_argument("--crf", type=int, default=25)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--last", type=int)
    ap.add_argument("--every", type=int, default=1, help="use every n-th frame")
    a = ap.parse_args()
    encode(frames(a), a.out, a.fps, a.crf)
