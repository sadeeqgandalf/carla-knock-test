#!/usr/bin/env python3
"""Choose the KITTI drives for the blind tests by rule, before the monitor sees any of them.

    knock/pick_kitti_drives.py first  > knock/blind_drives.txt
    knock/pick_kitti_drives.py second > knock/blind_drives_2.txt
    knock/pick_kitti_drives.py third  > knock/blind_drives_3.txt

First: the lowest-numbered synced drives of 100 to 500 frames that calib-drift-monitor has never opened, the
first 12 recorded on 26 September 2011 and the first 3 from the other days.

Second: every drive of 100 to 500 frames that is left and in which the car covers at least 100 metres, so that
the monitor's window can fill both before and after a knock half-way. In the first test the car was parked on
three drives, which says nothing about false alarms on the road.

Third: every drive that is left with more than 500 frames. The first two tests are 13 minutes of driving
together, too little to say how often the alarm goes off by mistake. This one is counted by the minute that the
monitor is at work, not by the drive, and a parked car adds no minutes, so the 100 metres are not needed.

Only the index of each archive and, for the second list, the car's motion records are read here, so nothing
about how the monitor does on a drive can influence the choice.
"""
import io
import math
import struct
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

BASE = "https://s3.eu-central-1.amazonaws.com/avg-kitti/raw_data"
OPENED = {f"2011_09_26_drive_{n}" for n in "0005 0015 0079 0009 0011 0013 0018 0027 0048 0056".split()}
OPENED |= {"2011_09_28_drive_0002", "2011_09_29_drive_0026", "2011_09_30_drive_0016"}
DAYS = [("2011_09_26", 117), ("2011_09_28", 222), ("2011_09_29", 124), ("2011_09_30", 34), ("2011_10_03", 47)]  # and the last drive number of each


def get(url, method="GET", **headers):
    """The body and headers of one request. The network may hiccup, but a missing drive is an answer."""
    for attempt in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers, method=method), timeout=60) as r:
                return r.read(), r.headers
        except urllib.error.HTTPError:
            raise
        except OSError:
            time.sleep(2 + 4 * attempt)
    raise SystemExit(f"no answer from {url}")


class Remote(io.RawIOBase):
    """A file on the server, read piece by piece, so that zipfile can open an archive without downloading it."""

    def __init__(self, url):
        self.url, self.at = url, 0
        self.size = int(get(url, "HEAD")[1]["Content-Length"])

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, offset, whence=0):
        self.at = offset + (0, self.at, self.size)[whence]
        return self.at

    def readinto(self, buffer):
        n = min(len(buffer), self.size - self.at)
        if n <= 0:
            return 0
        buffer[:n] = get(self.url, Range=f"bytes={self.at}-{self.at + n - 1}")[0]
        self.at += n
        return n


def frames(drive):
    """Number of colour photos in the drive, or None if there is no such drive."""
    url = f"{BASE}/{drive}/{drive}_sync.zip"
    try:
        tail, _ = get(url, Range="bytes=-65558")
    except urllib.error.HTTPError:
        return None
    end = tail.rfind(b"PK\x05\x06")
    size, start = struct.unpack("<II", tail[end + 12:end + 20])
    if start == 0xFFFFFFFF:  # an archive over 4 GB says "too large" here and keeps the real numbers elsewhere
        with zipfile.ZipFile(Remote(url)) as z:
            return sum("/image_02/data/0" in name for name in z.namelist())
    index, _ = get(url, Range=f"bytes={start}-{start + size - 1}")
    return index.count(b"/image_02/data/0")


def metres(drive):
    """How far the car goes, from its forward and sideways speed ten times a second."""
    with zipfile.ZipFile(io.BufferedReader(Remote(f"{BASE}/{drive}/{drive}_sync.zip"), 1 << 18)) as z:
        records = [z.read(n).split() for n in sorted(z.namelist()) if "/oxts/data/0" in n]
    return sum(math.hypot(float(r[8]), float(r[9])) for r in records) / 10


def first(days, wanted):
    found = []
    for day, last in days:
        for n in range(1, last + 1):
            drive = f"{day}_drive_{n:04d}"
            if len(found) < wanted and drive not in OPENED:
                count = frames(drive)
                if count is not None:
                    fits = 100 <= count <= 500
                    print(f"{drive}: {count} frames{', chosen' if fits else ''}", file=sys.stderr, flush=True)
                    found += [drive] * fits
    return found


def left_over(fits, *used, least=0):
    """Every drive with a fitting number of frames that is on none of the lists used so far, if the car goes at least so many metres."""
    found, seen = [], OPENED | {drive for name in used for drive in (Path(__file__).parent / name).read_text().split()}
    for day, last in DAYS:
        for n in range(1, last + 1):
            drive = f"{day}_drive_{n:04d}"
            if drive in seen or (count := frames(drive)) is None:
                continue
            if not fits(count):
                print(f"{drive}: {count} frames", file=sys.stderr, flush=True)
                continue
            far = metres(drive) if least else 0
            print(f"{drive}: {count} frames{f', {far:.0f} m' if least else ''}{', chosen' if far >= least else ''}", file=sys.stderr, flush=True)
            found += [drive] * (far >= least)
    return found


if __name__ == "__main__":
    if sys.argv[1:] == ["first"]:
        print("\n".join(first(DAYS[:1], 12) + first(DAYS[1:], 3)))
    elif sys.argv[1:] == ["second"]:
        print("\n".join(left_over(lambda n: 100 <= n <= 500, "blind_drives.txt", least=100)))
    elif sys.argv[1:] == ["third"]:
        print("\n".join(left_over(lambda n: n > 500, "blind_drives.txt", "blind_drives_2.txt")))
    else:
        sys.exit(__doc__)
