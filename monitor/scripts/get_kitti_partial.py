#!/usr/bin/env python3
"""Download KITTI raw drives, fetching only the files this project reads.

A drive archive holds four cameras; this project reads one, plus the lidar
scans and the small GPS/IMU records. The directory at
the end of a zip archive says where each member sits, so only those byte ranges
are requested, into a sparse file that the standard zip reader can then open.
That is about two thirds of each archive.

    scripts/get_kitti_partial.py DEST 2011_09_26_drive_0005 2011_09_29_drive_0026 ...

scripts/get_kitti.sh does the same job by downloading whole archives with curl.

KITTI raw data is (c) Karlsruhe Institute of Technology and Toyota Technological
Institute at Chicago, licensed CC BY-NC-SA 3.0. https://www.cvlibs.net/datasets/kitti/
"""
import os, sys, time, zipfile, urllib.request

BASE = "https://s3.eu-central-1.amazonaws.com/avg-kitti/raw_data"
WANT = ("/image_02/data/", "/velodyne_points/data/", "/oxts/data/")
CHUNK = 8 * 1024 * 1024


def fetch(url, lo, hi, tries=8):
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"Range": f"bytes={lo}-{hi}"})
            with urllib.request.urlopen(req, timeout=180) as r:
                data = r.read()
            if len(data) == hi - lo + 1:
                return data
        except OSError:  # network hiccup: wait and retry
            pass
        time.sleep(3 + 3 * attempt)
    raise SystemExit(f"giving up on bytes {lo}-{hi} of {url}")


def open_directory(url, sparse, size):
    """The archive's directory is at its very end. Four megabytes hold it, except for the longest drives."""
    for megabytes in (4, 16, 64):
        tail = min(size, megabytes * 1024 * 1024)
        with open(sparse, "wb") as f:
            f.truncate(size)
            f.seek(size - tail); f.write(fetch(url, size - tail, size - 1))
        try:
            return zipfile.ZipFile(sparse)
        except zipfile.BadZipFile:
            pass
    raise SystemExit(f"no directory at the end of {url}")


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    dest = os.path.abspath(sys.argv[1])
    os.makedirs(os.path.join(dest, ".zips"), exist_ok=True)
    for drive in sys.argv[2:]:
        date = drive.split("_drive_")[0]
        done = os.path.join(dest, date, drive + "_sync", ".complete")
        if os.path.exists(done):
            print(f"{drive}: already present", flush=True); continue
        calib = os.path.join(dest, date, "calib_velo_to_cam.txt")
        if not os.path.exists(calib):
            zpath = os.path.join(dest, ".zips", date + "_calib.zip")
            urllib.request.urlretrieve(f"{BASE}/{date}_calib.zip", zpath)
            with zipfile.ZipFile(zpath) as z:
                for n in z.namelist():
                    if not os.path.normpath(os.path.join(dest, n)).startswith(dest + os.sep): raise SystemExit("unsafe path")
                z.extractall(dest)
        url = f"{BASE}/{drive}/{drive}_sync.zip"
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60) as r:
            size = int(r.headers["Content-Length"])
        sparse = os.path.join(dest, ".zips", drive + "_sync.partial.zip")
        z = open_directory(url, sparse, size)
        infos = sorted(z.infolist(), key=lambda i: i.header_offset)
        # byte span of each wanted member: from its header to the next member's header
        spans = []
        for k, info in enumerate(infos):
            if info.is_dir() or not any(w in info.filename for w in WANT): continue
            end = infos[k + 1].header_offset if k + 1 < len(infos) else z.start_dir
            spans.append([info.header_offset, end])
        spans.sort()
        merged = []
        for lo, hi in spans:
            if merged and lo <= merged[-1][1]: merged[-1][1] = max(merged[-1][1], hi)
            else: merged.append([lo, hi])
        total = sum(hi - lo for lo, hi in merged)
        print(f"{drive}: fetching {total / 1e6:.0f} MB of {size / 1e6:.0f} MB", flush=True)
        with open(sparse, "r+b") as f:
            for lo, hi in merged:
                pos = lo
                while pos < hi:
                    end = min(pos + CHUNK, hi)
                    f.seek(pos); f.write(fetch(url, pos, end - 1)); pos = end
        z = zipfile.ZipFile(sparse)
        n = 0
        for info in z.infolist():
            if info.is_dir() or not any(w in info.filename for w in WANT): continue
            target = os.path.normpath(os.path.join(dest, info.filename))
            if not target.startswith(dest + os.sep): raise SystemExit(f"unsafe path in archive: {info.filename}")
            z.extract(info, dest); n += 1
        z.close(); os.remove(sparse)
        open(done, "w").close()
        print(f"{drive}: {n} files extracted", flush=True)


if __name__ == "__main__":
    main()
