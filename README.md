# carla-knock-test

A self-driving car's camera gets knocked by one degree. From then on every laser point lands on the wrong pixel, and nothing announces it. My [first monitor](monitor/README.md) could notice, but it cried wolf: it raised the alarm on 5 of 9 real drives with nothing wrong.

On real drives there is no way to know why, because nobody knows exactly how the sensors were mounted. In a simulator there is. This project uses CARLA to find out what fools the monitor, fixes it, and then tests the fix on fifteen real drives it had never seen.

![A simulated street at 86 km/h with laser dots drawn on it, as recorded and corrected, side by side](docs/film/speed.gif)

*86 km/h, shown at half speed. Nothing is wrong with the camera. On the left the dots slide off the mailbox and the cabinet only because the car is moving. On the right that motion is taken out.*

**See it move:** run `./page.sh` for the interactive page. You can turn the camera, speed up the car and watch what the monitor makes of it.

## Did it work on real roads?

Fifteen KITTI drives, chosen by number and length alone, and first shown to the monitor after its settings were frozen:

<!-- begin blind -->
|  | before | after the four fixes |
|---|---|---|
| Nothing is wrong. **Does the alarm go off?** | **on 7 of 15 drives** | **on 4 of 15 drives** |
| Nothing is wrong. Single checks that read as knocked | 68 of 224 (30%) | 20 of 176 (11%) |
| The camera is 0.5° out. Is the window flagged? | 193 of 224 (86%) | 158 of 176 (90%) |
| The camera is 0.75° out. Is the window flagged? | 223 of 224 (100%) | 163 of 176 (93%) |
| The camera is 1° out. Is the window flagged? | 224 of 224 (100%) | 169 of 176 (96%) |
| The camera is 1° out. Is it corrected to within 0.3°? | 120 of 224 (54%) | 123 of 176 (70%) |
| Knocked by 0.5° half-way, on drives that are otherwise quiet. Does the alarm follow? | 5 of 8 replays, 4.8 s later | 3 of 8 replays, 8.5 s later |
| Knocked by 1° half-way, on drives that are otherwise quiet. Does the alarm follow? | 5 of 8 replays, 5.5 s later | 3 of 8 replays, 8.7 s later |
<!-- end blind -->

![Every check on each of the fifteen drives, before and after the four fixes](docs/blind.svg)

*Each square is one check, every 1.5 seconds of driving. Nothing is wrong with the camera on any of these drives, so every filled orange square is a mistake.*

Every other table: [results/README.md](results/README.md).

## What was fooling it

<!-- begin causes -->
| What fools it | How the simulator shows it, with nothing wrong | The fix |
|---|---|---|
| **The lidar turns while the car drives.** It sees the left a moment before the photo and the right a moment after, so the dots slide as if the camera had been turned. | Same street, same photos: the sideways reading goes from −0.03° standing still to −0.10° at 120 km/h. | Move every point to where it was at the moment of the photo (`--sweep cw`). At 120 km/h it reads +0.00°. |
| **The last laser ring to hit a wall lands just under its top edge**, never above it. Along a wall every scene is wrong the same way. | 28 of 220 checks read as knocked. | Put the edge half-way to the ring that passed over it (`--place boundary`). Then it is 12 of 220. |
| **A parked car sees one scene 25 times.** The monitor adds up 25 scenes so that their oddities average out, and here nothing does. | 15% of checks read as knocked with one place in the window, 5% with 25. | Count a scene only once the car has moved a metre (`--min-travel 1`). |
| **A few odd scenes can outweigh all the others.** A real knock is wrong in every scene. | Of the 220 checks with the fixes above, 12 still read as knocked. | Let every scene vote, and ignore a reading they don't back (`--min-agreement 5.5`). That leaves 3, and keeps 99% of the real errors found. |
<!-- end causes -->

<details>
<summary>The four changes, precisely</summary>

- **Sweep.** The lidar turns clockwise once every 0.1 s and faces straight ahead when the camera fires, so a point at azimuth *a* was measured at *t* = −*a* / 2π × 0.1 s. It is turned by the yaw rate × *t* and moved by the velocity × *t*, both from the car's motion sensors. This runs on the outline points after they are found, because neighbours along a ring are only neighbours in the order the sensor measured them.
- **Edge.** An outline point is the nearer end of a jump in distance between two neighbouring beams. Its distance stays, and its direction becomes the middle of the two beams.
- **Movement.** A frame enters the 25-frame window only if the car has travelled at least a metre since the last one that did.
- **Vote.** For each scene, the gain from the suggested calibration is (after − before) / (after + before), in units of that scene's own score, so a busy scene counts no more than an empty one. The vote is the mean gain divided by its standard error. Below the cut-off, a check neither raises nor clears the alarm.

</details>

## How the simulator answers the question

**The lidar really turns.** CARLA's lidar can take a whole turn in one instant, which would hide the very effect I was after. So the recorder moves the sensors forward a thousandth of a second at a time while the beam goes round, and joins the slices into one scan.

**Only one thing changes at a time.** Photos and laser sweeps are recorded in two passes over exactly the same spots, 4 m apart. One set of photos is then paired with sweeps taken at 0, 30, 60, 90 and 120 km/h. The street, the light and the camera are identical, so any difference in the reading is down to speed.

**The truth is known, and checked.** The camera's mount is exact because I set it. To be sure the exported files say the same, the laser points are projected with them and compared with the distances CARLA itself reports behind each pixel. The shift that fits best is never more than a quarter of a pixel, or 0.02°: see [results/geometry](results/geometry).

**The recordings look like KITTI's.** Same folder layout, same picture size and lens, same 64 beams. The monitor reads simulated and real drives with the same code and cannot tell which is which.

## How the test was kept fair

- The fifteen drives were picked by a rule that reads nothing but each drive's number and length: [knock/pick_kitti_drives.py](knock/pick_kitti_drives.py).
- The two settings that were open, where to place an outline point and how many scenes must agree, were set by a rule from the simulator and the twelve real drives the first project had already used: [knock/choose_settings.py](knock/choose_settings.py). The other fixes have no number to tune beyond "the car must move a metre".
- The settings were committed before the monitor was run on any of the fifteen. The git history shows the order.
- CI recomputes every number in this README and on the page from the result files.

## What it still can't do

- **It needs the car's speed.** The correction takes speed and turning rate from the car. KITTI has a precise GPS unit for that; wheel speeds would do, but I have not tried them.
- **Rotation only.** A camera that slides sideways without turning goes unnoticed.
- **CARLA is cleaner than the world.** No traffic, no vibration, and leaves that do not move. At night and in the rain only the photos change: a real lidar would also see the drops. The simulator was good for finding causes. The fifteen real drives are the evidence.

## Run it

The monitor, on any drive from [KITTI](https://www.cvlibs.net/datasets/kitti/raw_data.php):

```bash
cmake -S monitor -B monitor/build && cmake --build monitor/build -j
monitor/scripts/get_kitti.sh data 2011_09_26_drive_0005
monitor/build/cdm monitor --drive data/2011_09_26/2011_09_26_drive_0005_sync $(cat knock/new_settings.txt) --out out.csv
```

The simulator part needs [CARLA 0.9.16](https://github.com/carla-simulator/carla/releases/tag/0.9.16), Python 3.12 and a graphics card. It was recorded on a laptop with 4 GB of video memory.

```bash
python3.12 -m venv .venv && .venv/bin/pip install carla==0.9.16 numpy pillow pytest imageio-ffmpeg
tools/server.sh start                # CARLA in the background, with a cap on its memory
knock/record_towns.sh DATA           # five streets, five speeds
knock/record_extras.sh DATA          # films, knocks, night, rain
tools/server.sh stop
.venv/bin/python knock/measure.py causes --data DATA --out results/carla
```

`knock/measure.py --help` lists the other steps, in order. `tools/summarise.py` then rebuilds the tables.

## Where things are

| | |
|---|---|
| [knock/record.py](knock/record.py) | drives a street in CARLA and saves it in KITTI's layout |
| [knock/geometry.py](knock/geometry.py) | the frames, poses and routes behind it, tested without CARLA |
| [knock/measure.py](knock/measure.py) | runs every experiment |
| [monitor/](monitor/) | the C++ monitor, brought in as it was. Each change to it is one commit after that |
| [results/](results/) | the CSV file behind every number |
| [docs/](docs/) | the interactive page |

## Data and licences

The code is under the MIT licence. The simulated pictures show [CARLA](https://github.com/carla-simulator/carla)'s own towns, which are shared under CC-BY (Dosovitskiy et al., *CARLA: An Open Urban Driving Simulator*, CoRL 2017). The opening scene of the page is made from the [KITTI dataset](https://www.cvlibs.net/datasets/kitti/), © Karlsruhe Institute of Technology and Toyota Technological Institute at Chicago, under [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/): non-commercial use only. The method follows Levinson and Thrun, *Automatic Online Calibration of Cameras and Lasers* (RSS 2013).
