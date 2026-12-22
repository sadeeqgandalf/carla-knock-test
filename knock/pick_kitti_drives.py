#!/usr/bin/env python3
"""Choose the KITTI drives for the blind test by rule, from drive numbers and lengths alone.

    knock/pick_kitti_drives.py > knock/blind_drives.txt

The rule: the lowest-numbered synced drives of 100 to 500 frames that calib-drift-monitor has never opened,
the first 12 recorded on 26 September 2011 and the first 3 from the other days. Nothing but the index of
each archive is read here, so nothing about how the monitor does on a drive can influence the choice.
"""
import struct
import sys
import urllib.error
import urllib.request

BASE = "https://s3.eu-central-1.amazonaws.com/avg-kitti/raw_data"
OPENED = {f"2011_09_26_drive_{n}" for n in "0005 0015 0079 0009 0011 0013 0018 0027 0048 0056".split()}
OPENED |= {"2011_09_28_drive_0002", "2011_09_29_drive_0026", "2011_09_30_drive_0016"}


def get(url, **headers):
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60)


def frames(drive):
    """Number of colour photos in the drive, or None if there is no such drive."""
    url = f"{BASE}/{drive}/{drive}_sync.zip"
    try:
        tail = get(url, Range="bytes=-65558").read()
    except urllib.error.HTTPError:
        return None
    end = tail.rfind(b"PK\x05\x06")
    size, start = struct.unpack("<II", tail[end + 12:end + 20])
    index = get(url, Range=f"bytes={start}-{start + size - 1}").read()
    return index.count(b"/image_02/data/0")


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


if __name__ == "__main__":
    print("\n".join(first([("2011_09_26", 117)], 12) + first([("2011_09_28", 222), ("2011_09_29", 124), ("2011_09_30", 34), ("2011_10_03", 47)], 3)))
