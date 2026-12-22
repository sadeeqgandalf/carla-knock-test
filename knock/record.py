#!/usr/bin/env python3
"""Drive a street in CARLA and save what the camera and the lidar saw in KITTI's raw-data layout.

Photos and laser sweeps are recorded in two passes over exactly the same spots. Nothing in the town
moves, so the passes agree, and one set of photos can be paired with sweeps taken at any speed.

    knock/record.py photos --out DIR --town Town02 --start 10 [--weather ClearNoon] [--knock 0,1,0 --knock-from 125]
    knock/record.py sweeps --out DIR --town Town02 --start 10 --speeds 0,50,100
    knock/record.py check  --out DIR --town Town02 --start 10

Writes DIR/calib_*.txt, DIR/photos/<name>/, DIR/sweeps/<name>/ and DIR/motion/<name>/, then joins every
pair of photos and sweeps into a drive folder that cdm can open: DIR/<photos>--<sweeps>_sync.
"""
import argparse
import json
import os
import queue
import sys
import time
from pathlib import Path

import carla
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from knock.geometry import (LIDAR_FROM_CARLA, Route, camera_from_lidar, fov_for_focal, intrinsics, kitti_order, knocked,  # noqa: E402
                            pitch_yaw_roll, pose)

WIDTH, HEIGHT, FOCAL = 1242, 375, 721.5377  # KITTI's colour camera
FOV = fov_for_focal(WIDTH, FOCAL)
LIDAR_HEIGHT = 1.73
CAMERA_MOUNT = pose(x=0.27, y=-0.06, z=-0.08)  # from the lidar: ahead, a little left, a little lower

# The Velodyne HDL-64E: two blocks of 32 lasers, 2000 shots per laser per turn, ten turns a second, clockwise.
BLOCKS = [(2.0, -8.33), (-8.83, -24.33)]
SHOTS_PER_TURN, TURN_S, TICK_S = 2000, 0.1, 0.001
HALF_SHOT = pose(yaw=180 / SHOTS_PER_TURN)  # aims shots at the middle of cdm's 0.18 degree columns, not their edges


def follow_lane(world_map, start, length):
    """Road points a metre apart, going the straightest way through every junction."""
    here = world_map.get_waypoint(world_map.get_spawn_points()[start].location)
    points = []
    for _ in range(int(length)):
        p = here.transform.location
        points.append((p.x, p.y, p.z))
        ahead = here.next(1.0)
        if not ahead:
            raise SystemExit(f"the road from start {start} ends after {len(points)} m")
        turn = lambda w: abs((w.transform.rotation.yaw - here.transform.rotation.yaw + 180) % 360 - 180)
        here = min(ahead, key=turn)
    return points


def to_carla(m):
    p, y, r = (float(a) for a in pitch_yaw_roll(m))
    return carla.Transform(carla.Location(*(float(v) for v in m[:3, 3])), carla.Rotation(pitch=p, yaw=y, roll=r))


class Rig:
    """Sensors that go exactly where they are told and answer once per tick."""

    def __init__(self, args):
        self.client = carla.Client("127.0.0.1", args.port)
        self.client.set_timeout(120)
        self.world = self.client.get_world()
        if self.world.get_map().name.split("/")[-1] != args.town:
            self.world = self.client.load_world(args.town)
        self.sensors, self.inbox = [], queue.Queue()
        self.route = Route(follow_lane(self.world.get_map(), args.start, 1.08 * args.frames * args.spacing + 40))  # smoothing cuts corners
        self.spots = 8 + np.arange(args.frames) * args.spacing
        if self.spots[-1] > self.route.length - 8:
            raise SystemExit("route too short for that many frames")

    def settings(self, tick_s, draw):
        s = self.world.get_settings()
        s.synchronous_mode, s.fixed_delta_seconds, s.no_rendering_mode = True, tick_s, not draw
        self.world.apply_settings(s)

    def add(self, kind, **options):
        bp = self.world.get_blueprint_library().find(f"sensor.{kind}")
        for key, value in options.items():
            bp.set_attribute(key, str(value))
        sensor, i = self.world.spawn_actor(bp, to_carla(self.lidar_at(self.spots[0]))), len(self.sensors)
        sensor.listen(lambda data: self.inbox.put((i, data)))
        self.sensors.append(sensor)

    def add_camera(self, kind="camera.rgb"):
        lens = {f"lens_{k}": 0 for k in ("circle_multiplier", "k", "kcube", "x_size", "y_size")}  # a perfect pinhole
        extra = {"motion_blur_intensity": 0, "lens_flare_intensity": 0, "fstop": 22} if kind == "camera.rgb" else {}
        self.add(kind, image_size_x=WIDTH, image_size_y=HEIGHT, fov=FOV, **lens, **extra)

    def add_lidar(self, sector, noise):
        for upper, lower in BLOCKS:
            self.add("lidar.ray_cast", channels=32, upper_fov=upper, lower_fov=lower, range=120, noise_stddev=noise,
                     rotation_frequency=360 / sector / TURN_S, horizontal_fov=sector, points_per_second=int(32 * SHOTS_PER_TURN / TURN_S),
                     dropoff_general_rate=0, dropoff_zero_intensity=0, dropoff_intensity_limit=0)

    def lidar_at(self, s):
        return self.route.pose(s, LIDAR_HEIGHT)

    def tick(self, poses):
        """Put sensor i at poses[i], advance one tick, and return the measurements in the same order."""
        wanted = [to_carla(p) for p in poses]
        self.client.apply_batch_sync([carla.command.ApplyTransform(s.id, t) for s, t in zip(self.sensors, wanted)], False)
        frame, got = self.world.tick(120), {}
        while len(got) < len(self.sensors):
            i, data = self.inbox.get(timeout=120)
            if data.frame == frame:
                got[i] = data
        for i, t in enumerate(wanted):
            if got[i].transform.location.distance(t.location) > 0.002:
                raise RuntimeError(f"sensor {i} was not where it was told to be: {got[i].transform.location} instead of {t.location}")
        return [got[i] for i in range(len(wanted))]

    def close(self):
        self.settings(0.05, True)
        for s in self.sensors:
            s.stop()
            s.destroy()
        s = self.world.get_settings()
        s.synchronous_mode, s.fixed_delta_seconds = False, None
        self.world.apply_settings(s)


def picture(data):
    return np.frombuffer(data.raw_data, np.uint8).reshape(data.height, data.width, 4)[:, :, 2::-1]


def take_photos(rig, args, out):
    """One photo per spot. The scene is held still for a few ticks so that smoothing between frames settles."""
    weather = getattr(carla.WeatherParameters, args.weather)
    weather.wind_intensity = 0.0  # moving leaves are drawn but not felt by the lidar
    rig.world.set_weather(weather)
    rig.settings(0.05, True)
    rig.add_camera()
    out.mkdir(parents=True, exist_ok=True)
    knock = [float(v) for v in args.knock.split(",")] if args.knock else None
    for i, s in enumerate(rig.spots):
        camera = rig.lidar_at(s) @ CAMERA_MOUNT
        if knock and i >= args.knock_from:
            camera = knocked(camera, knock)
        for _ in range(args.settle + (20 if i == 0 else 0)):
            data = rig.tick([camera])[0]
        Image.fromarray(picture(data)).save(out / f"{i:010d}.png", compress_level=1)
        progress("photo", i, len(rig.spots))


class Sweeper:
    """Turns ticks of a few degrees each into whole sweeps, at several car speeds at once."""

    def __init__(self, rig, speeds, sector, noise):
        self.rig, self.speeds = rig, speeds
        self.ticks = round(sector / 360 * TURN_S / TICK_S)
        rig.settings(TICK_S, False)
        for _ in speeds:
            rig.add_lidar(sector, noise)
        start = [rig.lidar_at(rig.spots[0]) @ HALF_SHOT] * len(rig.sensors)
        for _ in range(3 * self.ticks):  # until the next tick is the first of a sweep
            angle = rig.tick(start)[0].horizontal_angle % (2 * np.pi)
            if min(angle, abs(angle - np.radians(sector))) < 1e-3:
                break
        else:
            raise RuntimeError("the lidar never came round to its starting angle")

    def sweep(self, s):
        """One scan per speed, as N x 4 arrays in KITTI's layout, for the moment the car passes `s`."""
        actual = [self.rig.route.speed(s, v) for v in self.speeds]
        parts = [[] for _ in self.speeds]
        for k in range(self.ticks):
            t = (k + 0.5 - self.ticks / 2) * TICK_S  # zero when the lidar faces straight ahead, which is when the photo is taken
            poses = [p for v in actual for p in [self.rig.lidar_at(s + v * t) @ HALF_SHOT] * len(BLOCKS)]
            for i, data in enumerate(self.rig.tick(poses)):
                parts[i // len(BLOCKS)].append((i % len(BLOCKS), np.frombuffer(data.raw_data, np.float32).reshape(-1, 4).copy()))
        return actual, [as_kitti(p) for p in parts]


def as_kitti(parts):
    xyz = np.concatenate([p[:, :3] for _, p in parts]).astype(float) @ HALF_SHOT[:3, :3].T
    block = np.concatenate([np.full(len(p), b) for b, p in parts])
    elevation = np.degrees(np.arctan2(xyz[:, 2], np.hypot(xyz[:, 0], xyz[:, 1])))
    upper, lower = np.array(BLOCKS)[block].T
    ring = 32 * block + np.rint((upper - elevation) / (upper - lower) * 31).astype(int)
    xyz = xyz @ LIDAR_FROM_CARLA
    order = kitti_order(xyz, ring)
    strength = np.concatenate([p[:, 3] for _, p in parts])
    return np.column_stack([xyz, strength])[order].astype("<f4")


def take_sweeps(rig, args, out):
    speeds = [float(v) for v in args.speeds.split(",")]
    sweeper = Sweeper(rig, [v / 3.6 for v in speeds], args.sector, args.noise)
    names = [f"{v:03.0f}kmh" for v in speeds]
    for name in names:
        (out / "sweeps" / name).mkdir(parents=True, exist_ok=True)
        (out / "motion" / name).mkdir(parents=True, exist_ok=True)
    for i, s in enumerate(rig.spots):
        actual, scans = sweeper.sweep(s)
        for name, v, scan in zip(names, actual, scans):
            scan.tofile(out / "sweeps" / name / f"{i:010d}.bin")
            row = np.zeros(30)  # KITTI's oxts columns; 8 is forward speed, 19 is yaw rate
            row[8], row[19] = v, rig.route.yaw_rate(s, v)
            (out / "motion" / name / f"{i:010d}.txt").write_text(" ".join(f"{x:.9g}" for x in row) + "\n")
        progress("sweep", i, len(rig.spots))


def write_calibration(out):
    line = lambda m: " ".join(f"{v:.12e}" for v in np.asarray(m).ravel())
    R, t = camera_from_lidar(pose(), CAMERA_MOUNT)
    (out / "calib_velo_to_cam.txt").write_text(f"R: {line(R)}\nT: {line(t)}\n")
    P = np.column_stack([intrinsics(WIDTH, HEIGHT, FOV), np.zeros(3)])
    (out / "calib_cam_to_cam.txt").write_text(f"S_rect_02: {line([WIDTH, HEIGHT])}\nR_rect_00: {line(np.eye(3))}\nP_rect_02: {line(P)}\n")


def join(out):
    """Pair every set of photos with every set of sweeps, as links."""
    for photos in sorted((out / "photos").glob("*")):
        for sweeps in sorted((out / "sweeps").glob("*")):
            drive = out / f"{photos.name}--{sweeps.name}_sync"
            for part, source in (("image_02", photos), ("velodyne_points", sweeps), ("oxts", out / "motion" / sweeps.name)):
                (drive / part).mkdir(parents=True, exist_ok=True)
                if not (drive / part / "data").is_symlink():
                    (drive / part / "data").symlink_to(os.path.relpath(source, drive / part))


def check(rig, args, out):
    """Does the exported calibration put each laser point where the camera really sees that surface?

    CARLA's depth camera gives the true distance behind every pixel. The laser points are projected with
    the calibration files and compared with it, for the calibration as written and shifted by a few pixels.
    """
    R, t = camera_from_lidar(pose(), CAMERA_MOUNT)
    K = intrinsics(WIDTH, HEIGHT, FOV)
    spots = rig.spots[:: max(1, len(rig.spots) // 12)]
    rig.settings(0.05, True)
    rig.add_camera("camera.depth")
    depths = []
    for s in spots:
        for _ in range(4):
            data = rig.tick([rig.lidar_at(s) @ CAMERA_MOUNT])[0]
        b, g, r = (np.frombuffer(data.raw_data, np.uint8).reshape(HEIGHT, WIDTH, 4)[:, :, c].astype(float) for c in range(3))
        depths.append(1000 * (r + 256 * g + 65536 * b) / (256 ** 3 - 1))
    rig.sensors.pop().destroy()
    sweeper = Sweeper(rig, [0.0], args.sector, 0.0)
    pixels, z, truth_index = [], [], []
    for i, s in enumerate(spots):
        cam = sweeper.sweep(s)[1][0][:, :3] @ R.T + t
        cam = cam[(cam[:, 2] > 1) & (cam[:, 2] < 60)]
        uv = cam @ K.T
        pixels.append(uv[:, :2] / uv[:, 2:])
        z.append(cam[:, 2])
        truth_index.append(np.full(len(cam), i))
    uv, z, which, depths = np.concatenate(pixels), np.concatenate(z), np.concatenate(truth_index), np.stack(depths)
    inside = (uv[:, 0] > 4) & (uv[:, 0] < WIDTH - 5) & (uv[:, 1] > 4) & (uv[:, 1] < HEIGHT - 5)
    uv, z, which = uv[inside], z[inside], which[inside]

    def wrong(du, dv, part=slice(None)):
        u, v = np.rint(uv[part, 0] + du).astype(int), np.rint(uv[part, 1] + dv).astype(int)
        return np.mean(np.abs(depths[which[part], v, u] - z[part]) > 0.02 * z[part] + 0.05)

    steps = np.arange(-3, 3.01, 0.25)
    grid = np.array([[wrong(du, dv) for du in steps] for dv in steps])
    dv, du = np.unravel_index(grid.argmin(), grid.shape)
    result = {"points": int(len(z)), "wrong_surface_percent": round(100 * float(wrong(0, 0)), 2),
              "best_shift_px": [float(steps[du]), float(steps[dv])], "wrong_at_best_percent": round(100 * float(grid.min()), 2)}
    for name, lo, hi in (("left", 0, 310), ("middle", 310, 932), ("right", 932, WIDTH)):
        part = np.flatnonzero((uv[:, 0] >= lo) & (uv[:, 0] < hi))
        result[f"best_sideways_shift_{name}_px"] = float(steps[np.argmin([wrong(d, 0, part) for d in steps])])
    print(json.dumps(result, indent=1))
    (out / "check.json").write_text(json.dumps(result, indent=1) + "\n")


def progress(what, i, n):
    now = time.time()
    if i == 0:
        progress.start = now
    if i + 1 == n or (i + 1) % 25 == 0:
        print(f"  {what} {i + 1}/{n}, {now - progress.start:.0f} s", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["photos", "sweeps", "check"])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--town", default="Town02")
    ap.add_argument("--start", type=int, default=0, help="spawn point the street starts from")
    ap.add_argument("--frames", type=int, default=250)
    ap.add_argument("--spacing", type=float, default=4.0, help="metres between spots")
    ap.add_argument("--weather", default="ClearNoon")
    ap.add_argument("--settle", type=int, default=6, help="ticks to hold still before each photo")
    ap.add_argument("--knock", help="pitch,yaw,roll in degrees; turns the camera itself, the calibration files stay as they were")
    ap.add_argument("--knock-from", type=int, default=0)
    ap.add_argument("--name", help="folder name for the photos (default: the weather)")
    ap.add_argument("--speeds", default="0,50,100", help="km/h; the car slows down for bends")
    ap.add_argument("--sector", type=float, default=180, help="degrees of each turn to record, centred ahead")
    ap.add_argument("--noise", type=float, default=0.02, help="laser range noise in metres")
    ap.add_argument("--port", type=int, default=2000)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rig = Rig(args)
    try:
        if args.what == "photos":
            take_photos(rig, args, args.out / "photos" / (args.name or args.weather))
        elif args.what == "sweeps":
            take_sweeps(rig, args, args.out)
        else:
            check(rig, args, args.out)
        write_calibration(args.out)
        join(args.out)
    finally:
        rig.close()
    sys.stdout.flush()
    os._exit(0)  # the CARLA client can crash while Python shuts down


if __name__ == "__main__":
    main()
