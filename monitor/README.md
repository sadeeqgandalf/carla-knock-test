# calib-drift-monitor

> This is the copy inside [carla-knock-test](../README.md). It has gained `--sweep`, `--min-travel`, `--min-agreement`, `--place beam` and `--surroundings`, all off unless asked for, so the results below still hold. See [how those settings reduced false alarms](../ENGINEERING.md#what-was-fooling-the-rules).

A robot or self-driving car that carries a camera and a lidar (a spinning laser range finder) has to know exactly how the two are mounted relative to each other. That is the *calibration*. If a sensor is knocked, or its mount flexes by a fraction of a degree, every laser point lands on the wrong pixel, and nothing announces it.

This project watches the two sensors while the vehicle drives and raises an alarm when they stop lining up. It needs no calibration target and no stop. It uses whatever the vehicle happens to drive past.

**Status: it catches real errors, but it also raises false alarms, so it is not yet a monitor to rely on.** On nine drives held back for testing it flagged 98 to 100% of rotation errors of 0.75 degrees or more. It also raised an alarm on five of those nine drives when nothing was wrong. The false alarms cluster where the car is standing still or driving fast; the evidence is below.

- C++17 library and command-line tool. Eigen is the only library it links against.
- Measured on real data: 12 drives from the KITTI dataset, 3 used to choose the settings and 9 held back until the settings were frozen.
- More than a hundred unit tests, also run under AddressSanitizer and UndefinedBehaviorSanitizer.

![Laser points drawn on the camera image, with the calibration correct and with the camera turned by 1.5 degrees](docs/overlay.jpg)

*Laser points drawn on the camera image, coloured by distance. The small squares are the points the monitor uses: places where one object ends and something farther away begins.*

## Results on the held-out drives

The settings were chosen on three drives, frozen, and then run once on nine drives that had played no part in choosing them: 119 windows of 7.5 seconds each.

| Question | Answer on the held-out drives |
|---|---|
| A rotation error of 0.75 degrees or more is added. Is the window flagged? | 944 of 952 (99%) |
| An error of 0.5 degrees is added. Is the window flagged? | 204 of 238 (86%) |
| Nothing is added. Is the window flagged anyway? | 33 of 119 (28%) |
| The drive is replayed unchanged. Does the alarm go off? | on 5 of 9 drives |
| The camera is knocked by 1 degree half-way through, on the four drives that stay quiet otherwise. Does the alarm follow? | in 6 of 8 replays, 0.8 to 6.1 s later; the other 2 are on a drive that ends too soon |

The first two rows are what the monitor is for. The third and fourth are why it cannot be relied on yet: an alarm that goes off on more than half the drives with nothing wrong will be ignored.

![Estimated error against the error that was added, and the share of windows flagged and corrected](docs/detection.png)

### Known errors added to each window

For each window and error size, the calibration is rotated by that amount about two random axes, and the monitor is asked for its estimate and its correction.

| error added | trials | flagged (estimate at least 0.4 deg) | corrected to within 0.3 deg | error left: median | 90th percentile | worst |
|---|---|---|---|---|---|---|
| none | 119 | 33 (28%) | 72 (61%) | 0.25 deg | 0.70 deg | 25.7 deg |
| 0.25 deg | 238 | 98 (41%) | 152 (64%) | 0.24 deg | 0.81 deg | 25.8 deg |
| 0.5 deg | 238 | 204 (86%) | 154 (65%) | 0.23 deg | 0.79 deg | 25.9 deg |
| 0.75 deg | 238 | 234 (98%) | 147 (62%) | 0.24 deg | 0.76 deg | 26.1 deg |
| 1 deg | 238 | 236 (99%) | 144 (61%) | 0.25 deg | 1.27 deg | 25.5 deg |
| 1.5 deg | 238 | 236 (99%) | 118 (50%) | 0.30 deg | 3.30 deg | 27.1 deg |
| 2 deg | 238 | 238 (100%) | 103 (43%) | 0.63 deg | 3.93 deg | 27.8 deg |

Two things to read from this. The median error left after correcting stays near 0.25 degrees up to a 1 degree error, so a typical correction is good. But the tail is bad: one window in ten is left more than 0.7 degrees out, and a few run away by 25 degrees because the search has no limit on how far it may go.

### Drive by drive

| drive | windows | reading with nothing added: median | worst | windows read as bad | 1 deg added: corrected to within 0.3 deg | alarm when replayed unchanged |
|---|---|---|---|---|---|---|
| 2011_09_26 0009 | 25 | 0.17 deg | 0.24 deg | 0 | 50 of 50 | no |
| 2011_09_26 0011 | 11 | 0.31 deg | 1.42 deg | 3 | 14 of 22 | **yes** |
| 2011_09_26 0013 | 5 | 0.26 deg | 0.28 deg | 0 | 10 of 10 | no |
| 2011_09_26 0018 | 14 | 0.19 deg | 1.19 deg | 2 | 15 of 28 | **yes** |
| 2011_09_26 0027 | 8 | 0.32 deg | 25.68 deg | 3 | 5 of 16 | **yes** |
| 2011_09_26 0056 | 15 | 0.50 deg | 0.70 deg | 9 | 12 of 30 | **yes** |
| 2011_09_28 0002 | 21 | 0.70 deg | 0.72 deg | 14 | 16 of 42 | **yes** |
| 2011_09_29 0026 | 6 | 0.30 deg | 0.34 deg | 0 | 4 of 12 | no |
| 2011_09_30 0016 | 14 | 0.29 deg | 1.23 deg | 2 | 18 of 28 | no |

### Where the false readings come from

Grouping the 119 windows by how far the car travelled during the window:

| distance covered in the 7.5 s window | windows | read as bad with nothing added | median reading |
|---|---|---|---|
| under 2 m (standing still) | 30 | 16 (53%) | 0.70 deg |
| 2 to 50 m | 24 | 1 (4%) | 0.18 deg |
| 50 to 100 m | 42 | 7 (17%) | 0.20 deg |
| over 100 m (about 50 km/h and up) | 23 | 9 (39%) | 0.29 deg |

![Share of windows read as bad, by distance travelled](docs/motion.png)

- **Standing still.** The score is added up over 25 frames so that the quirks of any one scene average out. When the car stops, all 25 frames show the same scene and nothing averages out. On drive 09_28 0002 the car drives in and stops: the reading is 0.06 to 0.15 degrees while it drives in and for the first seconds of the stop, then jumps to 0.70 and stays there for as long as it stands. The lower panel below shows it. A stop is not always bad: on drive 09_29 0026 the car also stands still and the reading holds at 0.3. It depends on what the one scene happens to contain.
- **Driving fast.** The cause is not established. The lidar takes a tenth of a second to sweep a full turn, and KITTI's raw scans are not corrected for the distance the car covers in that time, which is a likely contributor. Fast roads also have fewer objects close by. On drive 0056, at a steady 50 km/h or so, the reading alternates between 0.2 and 0.5 to 0.7 degrees along the road, so speed alone does not explain it.
- **Runaway estimates.** On drive 0027, a fast and fairly empty road, the search walked 25 degrees away. It should refuse to answer instead.

The three development drives contain no window in which the car stands still and only 2 of 23 above 100 m, which is why none of this showed up before the held-out run.

![Two replays: a knock that is caught, and a false alarm while the car stands still](docs/timeline.png)

### Replays with the camera knocked part-way through

Each drive was replayed with the camera turned by 0.5 or 1 degree about a random axis at its mid-point, twice per size.

| knock | replays | alarm already raised before the knock (false) | alarm after the knock, drive quiet when unchanged | alarm after the knock, but the drive alarms unchanged too | no alarm | delay on the quiet drives: median | range |
|---|---|---|---|---|---|---|---|
| 0.5 deg | 18 | 4 | 6 | 6 | 2 | 4.2 s | 0.8 to 9.1 s |
| 1 deg | 18 | 4 | 6 | 6 | 2 | 3.4 s | 0.8 to 6.1 s |

Only the fourth column is evidence for the monitor. An alarm on a drive that also alarms when nothing is changed would have gone off anyway. The replays with no alarm are all on drive 0013, which ends 7 seconds after the knock: too soon for two bad checks in a row. The 0.8 second delays are on drive 09_30 0016, where a check just before the knock already read as bad; the knock supplied the second bad check, so they are quicker than the method can honestly claim.

### What would come next

None of this is done. It is what the evidence points to.

1. Add a frame to the window only when the car has moved a set distance since the last one, so that a stop cannot fill the window with a single scene.
2. Correct each lidar sweep for the car's motion during the sweep, using the vehicle's speed.
3. Limit how far the search may go, and report "cannot tell" when the window has too little to look at.
4. Test on a fresh set of drives. The nine held-out drives have now been looked at, so they can no longer serve as a blind test.

## How it works

The method follows Levinson and Thrun, *Automatic Online Calibration of Cameras and Lasers* (RSS 2013), with four changes described in the next section.

1. **Lidar: find where objects end.** Each of the lidar's 64 lasers sweeps a ring around the car. Wherever the measured distance jumps by 0.3 m or more between neighbouring points, the nearer point sits on the outline of an object. The monitor looks for jumps both along a ring and between neighbouring rings.
2. **Camera: find where brightness changes.** A Sobel filter marks brightness edges, kept in two maps: one for upright outlines and one for level ones. Each edge is spread over a few pixels, so that a point landing next to an edge still earns part of the reward.
3. **Score a calibration.** Project every outline point into the image using the calibration under test, and add up the edge strength found under each one. Points from jumps along a ring read the upright-edge map; points from jumps between rings read the level-edge map. A higher total means the two sensors agree better. The total is taken over 25 frames spread across 7.5 seconds.
4. **Search nearby.** Try the 26 calibrations that differ by 0.4 degrees in pitch, yaw and roll. Move to the best if it scores higher, otherwise halve the step, down to 0.025 degrees. This takes about 300 scores.
5. **Decide.** The distance between the best-scoring calibration and the one in use is the estimated error. An estimate of 0.4 degrees or more counts as a bad check. Two bad checks in a row raise the alarm; two good ones clear it. A check runs every 1.5 seconds of driving.

## What changed from the paper, and what each change bought

Measured on the three development drives (23 windows of 7.5 seconds). Each row adds one change to the row above.

| method | windows reading under 0.4 deg with nothing added | worst reading | 1 deg errors corrected to within 0.3 deg |
|---|---|---|---|
| the paper's score: edges along rings, 34-pixel reach | 7 of 23 (30%) | 24.2 deg | 14 of 46 (30%) |
| + smoothness test on the lidar edges | 9 of 23 (39%) | 24.1 deg | 19 of 46 (41%) |
| + edges between rings | 10 of 23 (43%) | 23.6 deg | 22 of 46 (48%) |
| + 3-pixel reach | 21 of 23 (91%) | 0.93 deg | 44 of 46 (96%) |
| + edge maps matched by direction (the default) | 23 of 23 (100%) | 0.23 deg | 45 of 46 (98%) |
| *two-step search instead (tried, left out)* | 20 of 23 (87%) | 5.47 deg | 41 of 46 (89%) |

These are development numbers. The same 23 windows were used to pick the settings, so the 100% says the settings fit these three drives. It does not say the method works; the held-out results above are the ones that count.

Two caveats on the first row. "The paper's score" means its score function with this project's search and decision rule; the paper's own rule, which counts how many neighbouring calibrations score worse, was not reimplemented. And the paper used its own vehicle, camera and data, so the row shows how that score behaves on KITTI and says nothing about the paper's own results.

### Why the long reach fails

The paper spreads each camera edge so that the reward halves 34 pixels away. That gives the search a long reach, but it also lets one strong edge attract every point within tens of pixels, whether or not the lidar sees that edge. On drive 0015 the brightest edge is the line where trees meet the sky, which is above the lidar's field of view. The whole point cloud is pulled toward it:

![Score against rotation on drive 0015 for the long and the short reach](docs/reach.png)

With a 3-pixel reach a point has to land on an edge to be paid for it, and the score peaks where it should. The expected cost was a shorter search range. On the development drives it did not show at 1 degree (45 of 46 corrected). On the held-out drives the share corrected falls beyond 1 degree, to 50% at 1.5 degrees and 43% at 2, though those errors are still flagged.

### Tried and left out

These did not help on the development drives. Each is still available as a command-line switch unless noted.

- **Two-step search** (`--wide-gamma 0.98`): search the long-reach map to propose, then let the short-reach score decide. No gain on two drives and worse on the third, where the long-reach step wandered tens of degrees away to a pose with different points in view, so the two scores were no longer comparable.
- **Edges of log brightness** (`--brightness log`): meant to make outlines in shadow count as much as outlines in sunlight. It made drive 0015 clearly worse.
- **Moving each outline point halfway toward the beam that missed** (`--place boundary`): removes a small bias on the ray-traced test scene, but real windows became slightly less accurate.
- **Larger minimum jump, different weighting** (`--min-jump`, `--exponent`): no measurable effect.
- **A straightness test to reject rough ground**: no effect in either direction; removed from the code.

## How the evaluation was kept honest

- **Development drives** (settings were chosen on these): `2011_09_26` drives 0005, 0015 and 0079.
- **Held-out drives** (run once, after the settings were frozen): `2011_09_26` drives 0009, 0011, 0013, 0018, 0027, 0056; `2011_09_28` drive 0002; `2011_09_29` drive 0026; `2011_09_30` drive 0016. The last three were recorded on other days and have their own calibration files.
- **Drive 0015 started as a held-out drive.** With the settings of the time (the long reach) the monitor raised a false alarm on it. Fixing that meant studying the drive, so it became a development drive and seven more drives were downloaded to replace it. The false alarm is reported here rather than hidden: it is the reason for the largest change to the method.
- **A known error is added, not found.** KITTI's published calibration is treated as correct. The experiments rotate it by a known amount about a random axis and check whether the monitor notices and can undo it. The "camera knocked" replays move the laser points part-way through a recorded drive, which has the same effect on the data as the camera moving.
- **The held-out drives are now used up.** The breakdown by distance travelled was made after seeing their results. Any further change to the method needs a fresh set.

Reproduce everything with:

```bash
scripts/get_kitti_partial.py data 2011_09_26_drive_0005 2011_09_26_drive_0015 2011_09_26_drive_0079 \
    2011_09_26_drive_0009 2011_09_26_drive_0011 2011_09_26_drive_0013 2011_09_26_drive_0018 \
    2011_09_26_drive_0027 2011_09_26_drive_0056 2011_09_28_drive_0002 2011_09_29_drive_0026 \
    2011_09_30_drive_0016                              # about 8 GB
scripts/evaluate.sh data results test                  # held-out drives
scripts/ablation.sh data results/dev_ablation          # development drives, one variant per row
scripts/motion_breakdown.py data results/test          # distance travelled per window
scripts/figure_inputs.sh data results
scripts/summarise.py results/test                      # the held-out tables
scripts/summarise.py results/dev_ablation              # the development table
uv run --with matplotlib --with pillow scripts/figures.py results docs
```

## Two bugs worth remembering

**Ring order.** A KITTI lidar file is one long list of points, with no label saying which laser each came from. The first version split the list into rings at the line directly behind the car, where the angle wraps from +180 to -180 degrees. KITTI in fact starts each laser straight ahead, so every "ring" was the second half of one laser joined to the first half of the next. The clue was a seam straight ahead of the car that was always 0.27 m, whatever the car's speed. An effect of the car's motion would have grown with speed; a constant one had to be a bookkeeping error.

**Flat ground looks like an edge.** The ground gets farther away from one laser ring to the next, so every ground point shows a "jump" to its neighbour on the next ring. Using jumps between rings without a guard gave a median error of 6 degrees. The guard is a smoothness test: on a flat surface the neighbour on the other side is nearer by a similar amount, at a real outline it is not.

## Limits

- **False alarms**, as measured above: when the car stands still, at speed, and on roads with little to look at.
- **Rotation only.** The monitor estimates pitch, yaw and roll. It does not estimate a sensor sliding sideways.
- **It does not read zero on a correct calibration.** On the clean held-out drives the estimate with nothing added is 0.17 to 0.30 degrees. Whether that is a small error in KITTI's own calibration, a timing offset between the two sensors, or a bias of the method is not known. The monitor has a `baseline` option to subtract a reading taken at set-up; the results above do not use it.
- **Small errors are not separated from that offset.** A 0.25 degree error is flagged 41% of the time, against 28% with nothing added.
- **One sensor rig, daylight, one dataset.** Nothing here has been tested at night, in rain, or on another vehicle.
- **It replays recorded files.** There is no ROS 2 node yet.
- **Cost.** Replaying 15.4 seconds of driving takes 3.2 seconds on two threads of a laptop, with a peak of 124 MB of memory. One check is about 340 scores.

## Build and run

Needs a C++17 compiler and CMake 3.16 or newer. Eigen and GoogleTest are used from the system if installed, otherwise downloaded at configure time.

```bash
cmake -S . -B build && cmake --build build -j
ctest --test-dir build              # the unit tests and the end-to-end demo
./build/cdm demo                    # runs on a built-in ray-traced scene, no data needed
```

On real data:

```bash
scripts/get_kitti.sh data 2011_09_26_drive_0005
D=data/2011_09_26/2011_09_26_drive_0005_sync

./build/cdm monitor --drive $D --out monitor.csv                    # replay as recorded
./build/cdm monitor --drive $D --knock-deg 1 --out knocked.csv      # camera knocked half-way
./build/cdm inject  --drive $D --out inject.csv                     # known errors, per window
./build/cdm overlay --drive $D --frame 40 --out overlay.png         # draw the points on the image
```

`./build/cdm help` lists every option. With Docker: `docker build -t calib-drift-monitor . && docker run --rm calib-drift-monitor demo`.

## Layout

| Path | What is in it |
|---|---|
| `include/cdm/`, `src/` | the library: `lidar` (rings and outline points), `image` (edge maps), `objective` (the score), `search`, `monitor` (windowing and the alarm), `experiments` (error injection), `kitti` (file reading), `synthetic` (ray-traced test scene) |
| `apps/cdm.cpp` | the command-line tool |
| `tests/` | GoogleTest unit tests |
| `scripts/` | data download, evaluation, tables and figures |
| `results/` | the CSV files behind the tables and figures |
| `docs/` | figures |

## References, data and licences

- J. Levinson and S. Thrun, "Automatic Online Calibration of Cameras and Lasers", *Robotics: Science and Systems*, 2013.
- A. Geiger, P. Lenz, C. Stiller and R. Urtasun, "Vision meets Robotics: The KITTI Dataset", *International Journal of Robotics Research*, 2013.

The code is under the MIT licence (see `LICENSE`). `third_party/stb` holds the stb image reader and writer by Sean Barrett, public domain or MIT.

No KITTI data is stored in this repository. The figures in `docs/` that show camera images are derived from the KITTI dataset, © Karlsruhe Institute of Technology and Toyota Technological Institute at Chicago, and are shared under [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/), for non-commercial use only.
