# carla-knock-test

A self-driving car's camera gets knocked by one degree. From then on every laser point lands on the wrong pixel, and nothing announces it. My [first monitor](monitor/README.md) could notice, but it cried wolf: it raised the alarm on 5 of 9 real drives with nothing wrong.

On real drives it is hard to say why, because nobody knows exactly how the sensors were mounted. In a simulator I do. This project uses CARLA to find out what fools the monitor, fixes it, and tests the fixes on real drives it had never seen. Those showed two more causes that the simulator had missed.

![A simulated street at 86 km/h with laser dots drawn on it, as recorded and corrected, side by side](docs/film/speed.gif)

*86 km/h, shown at half speed. Nothing is wrong with the camera. On the left the dots slide off the mailbox and the cabinet only because the car is moving. On the right that motion is taken out.*

**See it move:** run `./page.sh` for the interactive page. You can turn the camera, speed up the car and watch what the monitor makes of it.

## Did it work on real roads?

<!-- begin short -->**Better, not solved.** On roads it had never seen, false alarms went from 4 drives to 2, and healthy checks that read as knocked from 19% to 4%. Real knocks are still noticed: 99% of checks see one of 1°, and when it came half-way down the road, the alarm followed on 8 of the 8 drives that had been quiet. Ten drives are few, so the checks say more than the drives. What still fools it is [further down](#what-it-still-cant-do).<!-- end short -->

The test ran on ten KITTI drives: every one that was left with 100 to 500 photos and at least 100 metres of driving. The monitor first saw them after its settings were frozen. A check compares the two sensors over 25 scenes, some 7.5 seconds of driving, and two bad ones in a row set off the alarm.

<!-- begin blind -->
|  | before | four fixes | all six fixes |
|---|---|---|---|
| Nothing is wrong. **Does the alarm go off?** | **on 4 of 10 drives** | **on 3 of 10 drives** | **on 2 of 10 drives** |
| Nothing is wrong. Checks that read as knocked | 37 of 195 (19%) | 28 of 174 (16%) | 7 of 174 (4%) |
| The camera is 0.5° out. Checks that notice | 181 of 195 (93%) | 163 of 174 (94%) | 162 of 174 (93%) |
| The camera is 0.75° out. Checks that notice | 195 of 195 (100%) | 168 of 174 (97%) | 172 of 174 (99%) |
| The camera is 1° out. Checks that notice | 195 of 195 (100%) | 167 of 174 (96%) | 173 of 174 (99%) |
| The camera is 3° out. Checks that notice | 194 of 195 (99%) | 156 of 174 (90%) | 167 of 174 (96%) |
| The camera is 1° out. Checks that correct it to within 0.3° | 143 of 195 (73%) | 116 of 174 (67%) | 140 of 174 (80%) |
| Knocked by 0.5° half-way down a drive without a false alarm. Does the alarm follow? | 5 of 6, 6.1 s later | 7 of 7, 8.8 s later | 8 of 8, 9.1 s later |
| Knocked by 1° half-way down a drive without a false alarm. Does the alarm follow? | 6 of 6, 5.4 s later | 7 of 7, 8.8 s later | 8 of 8, 8.2 s later |
| Both together, counting only drives that go on long enough for 25 scenes after the knock | 11 of 12 | 14 of 14 | 16 of 16 |
<!-- end blind -->

![Every check on each of the ten drives, before and after the six fixes](docs/blind.svg)

*Each square is one check, every 1.5 seconds of driving. Nothing is wrong with the camera on any of these drives, so every filled orange square is a mistake.*

This was the second such test. <!-- begin first -->The first came after four fixes, on fifteen other drives. False alarms fell from 7 drives to 4. The price is road: after a 1° knock half-way, the alarm followed on 3 of 8 quiet drives, down from 5 of 8, because 5 of them ended before the monitor had 25 new scenes. The false alarms that were left there led to the last two fixes.<!-- end first --> Every table is in [results/README.md](results/README.md).

## What was fooling it

<!-- begin causes -->
| What fooled it | How it shows, with nothing wrong | The fix |
|---|---|---|
| **The lidar turns while the car drives.** It sees the left a moment before the photo and the right a moment after, so the dots slide as if the camera had been turned. | Same street, same photos: the sideways reading goes from −0.03° standing still to −0.10° at 120 km/h. | Move every point to where it was at the moment of the photo (`--sweep cw`). At 120 km/h it reads 0.00°. |
| **The last laser ring to hit a wall lands just under its top edge**, never above it. Along a wall every scene is wrong the same way. | 28 of 220 checks read as knocked. | Put the edge half-way to the ring that passed over it (`--place boundary`). Then it is 12 of 220. |
| **A parked car sees one scene 25 times.** The monitor adds up 25 scenes so that their oddities average out, and here nothing does. | 15% of checks read as knocked with one place in the window, 5% with 25. | Count a scene only once the car has moved a metre (`--min-travel 1`). |
| **A few odd scenes can outweigh all the others.** A real knock is wrong in every scene. | Of the 220 checks with the fixes above, 12 still read as knocked. | Let every scene vote, and ignore a reading they don't back (`--min-agreement 5.5`). That leaves 3, and keeps 99% of the real errors found. With all six fixes the cut-off is 4. |
| **Leaves have edges everywhere.** The score adds up the edges under all the dots, so sliding them onto a tree pays, and so does turning more of them into the picture. | This had not come up in the simulator. On the real drives, without this fix, 12% of checks read as knocked. | Count an edge only for how far it stands out from the 15 pixels around it (`--surroundings 15`). That leaves 1%. |
| **A real lidar does not shine from one point.** KITTI's lasers sit 12 or 20 cm above the point the scan is measured from. Seen from there, the ring that passed over a near edge can seem to run below it, and half-way goes the wrong way. | It could not show in CARLA, where every laser is at that point. On the real drives, without this fix, 6% of checks read as knocked. | Measure where each laser sits from the scan itself, and follow the beam from there (`--place beam`). That leaves 1%. What remains of a one-degree error after correcting it falls from 0.15° to 0.11°. |
<!-- end causes -->

<details>
<summary>How each fix works, precisely</summary>

- **Sweep.** The lidar turns clockwise once every 0.1 s and faces straight ahead when the camera fires, so a point at azimuth *a* was measured at *t* = −*a* / 2π × 0.1 s. It is turned by the yaw rate × *t* and moved by the velocity × *t*, both from the car's motion sensors. This runs on the outline points after they are found, because neighbours along a ring are only neighbours in the order the sensor measured them.
- **Edge.** An outline point is the nearer end of a jump in distance between two neighbouring beams. It is moved half-way to where the other beam passed at that same distance.
- **Laser.** To know where the other beam passed, one has to know where it started. While the lidar turns, a laser's beam sweeps out a cone, so all its points satisfy height = *h* + *s* × distance. A straight-line fit gives *h*, how high the laser sits, and *s*, how steeply it points. <!-- begin cone -->In one scan from each of the 27 real drives seen by then, all 1,728 lasers fit such a line to within 3 mm.<!-- end cone --> In CARLA *h* is zero, and this changes nothing.
- **Movement.** A frame enters the 25-frame window only if the car has travelled at least a metre since the last one that did.
- **Vote.** What each scene gains from the suggested calibration is divided by that scene's own scale, so a busy scene counts no more than an empty one. The scale is what its points would earn on average ground; the version with four fixes used the two scores added up. The vote is the mean gain divided by its standard error. Below the cut-off, a check neither raises nor clears the alarm.
- **Surroundings.** The score is a sum over the outline points inside the picture, so it can be raised by finding texture, or by turning more points into the picture. Now every pixel of the edge map has the average of the square around it taken away. A point dropped at random then earns nothing on average, the same as a point outside the picture. A point that is both an upright and a level outline takes the average of the two maps, because taking the larger would pay for chance again.
- **Chance.** Zero now means "no better than chance", and that needed one more rule. Away from its peak the new score is flat, so after a knock of 5° the search ended anywhere, no scene backed it, and the monitor stayed silent. Now the calibration in use has to beat chance as well: its mean score over the scenes, divided by the standard error, must reach the same cut-off as the vote. If it does not, that counts as a knock whatever the search found. Only then does a second search look further away for the correction (`--wide-gamma 0.9`), on the old score, which can be felt from afar. It cannot raise an alarm by itself. <!-- begin big -->There is a price: on the 27 real drives seen by then, 94% to 98% of checks notice a knock of 2° to 10° in a random direction. With the first monitor it was 99% to 100%. Turned straight left, right, up or down by 2°, the camera slips past far more often: only 68% to 80% of checks notice. Kerbs and roofs slide along themselves in a sideways turn, posts when it turns up or down, so half of the edges still fit. Looking further away at every check brings that back to 94% to 98% (`--look-further always`).<!-- end big -->

</details>

## How the simulator answers the question

**The lidar really turns.** CARLA's lidar can take a whole turn in one instant, which would hide the very effect I was after. So the recorder moves the sensors forward a thousandth of a second at a time while the beam goes round, and joins the slices into one scan.

**Only one thing changes at a time.** Photos and laser sweeps are recorded in two passes over exactly the same spots, 4 m apart. One set of photos is then paired with sweeps taken at 0, 30, 60, 90 and 120 km/h. The street, the light and the camera are identical, so any difference in the reading is down to speed.

**The truth is known, and checked.** The camera's mount is exact because I set it. To be sure the exported files say the same, the laser points are projected with them and compared with the distances CARLA itself reports behind each pixel. The shift that fits best is never more than a quarter of a pixel, or 0.02°: see [results/geometry](results/geometry).

**The recordings look like KITTI's.** Same folder layout, same picture size and lens, same 64 beams. The monitor reads simulated and real drives with the same code.

## How the tests were kept fair

- The drives were picked by rules that read nothing but each drive's number, its length and how far the car goes: [knock/pick_kitti_drives.py](knock/pick_kitti_drives.py). The second rule takes all that were left, so there was nothing to pick.
- The open settings were set by one rule, the same both times, from the simulator and the real drives already seen by then: [knock/choose_settings.py](knock/choose_settings.py).
- They were committed before the monitor was run on any drive of the test that followed. The tags `frozen-1` and `frozen-2` mark the two moments.
- The fifteen drives of the first test showed me the last two causes, so they could no longer count as unseen. The result at the top rests on the ten of the second test alone.
- The tables here and the results on the page are written by [a script](tools/summarise.py) from the result files. CI runs it again and fails if anything differs.

## What it still can't do

- **It still cries wolf now and then.** Two of the ten roads raised a false alarm. On one the cause is my own fix: behind a kerb there is no gap to go half-way into, only pavement. With that step switched off the road stays quiet, but I found this by looking at a test drive, so it has to prove itself on new roads first. On the other, an old street with houses and parked cars close by, I haven't found the cause, and the first version had been quiet there.
- **It waits for the car to move.** A knock on a parked car is only noticed once the car has driven some 20 metres.
- **It needs the car's speed.** The correction takes speed and turning rate from the car. KITTI has a precise GPS unit for that; wheel speeds would do, but I have not tried them.
- **It only looks for turning.** A camera that slides instead either passes for a turned one or goes unnoticed. In a quick try on three drives, 10 cm to the side read as 0.25° to 0.3°, below the alarm limit of 0.4°, and 20 cm as 0.6°.
- **CARLA is cleaner than the world.** No traffic, no vibration, and leaves that do not move. At night and in the rain only the photos change: a real lidar would also see the drops. The simulator was good for finding causes. The real drives are the evidence.

## Run it

The monitor, on any drive from [KITTI](https://www.cvlibs.net/datasets/kitti/raw_data.php):

```bash
cmake -S monitor -B monitor/build && cmake --build monitor/build -j
monitor/scripts/get_kitti.sh data 2011_09_26_drive_0005
monitor/build/cdm monitor --drive data/2011_09_26/2011_09_26_drive_0005_sync $(cat knock/final_settings.txt) --out out.csv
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

The code is under the MIT licence. The simulated pictures show [CARLA](https://github.com/carla-simulator/carla)'s own towns, which are shared under CC-BY (Dosovitskiy et al., *CARLA: An Open Urban Driving Simulator*, CoRL 2017). The opening scene of the page and its forest road are made from the [KITTI dataset](https://www.cvlibs.net/datasets/kitti/), © Karlsruhe Institute of Technology and Toyota Technological Institute at Chicago, under [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/): non-commercial use only. The method follows Levinson and Thrun, *Automatic Online Calibration of Cameras and Lasers* (RSS 2013).
