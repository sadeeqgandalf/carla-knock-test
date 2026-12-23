# A warning light for a knocked camera

A self-driving car's camera gets knocked by one degree. Nothing announces it, but from then on the camera and the lidar, a spinning laser that measures distances, no longer agree on where things are. This is a warning light for that moment.

A small neural network looks at the photo and at the laser's dots, and says how far the camera has been turned and how sure it is of that. It practised on recorded drives, and nobody labelled a single photo by hand. In the car it runs inside a C++ program, in 8 bits, and keeps up with the camera on two processor threads. Rules written by hand do the same job beside it.

I let both sit the same blind test, on 19 roads that nobody had looked at: <!-- begin outcome -->each raised 2 false alarms in 47 minutes, where my first version raised 31. The rules notice small knocks a little better: 94% of the half-degree turns that matter, against 86%.<!-- end outcome --> [Why the rules won](net/README.md#why-the-rules-won)

*Built with PyTorch, ONNX Runtime, C++17 and the CARLA simulator. Tested on real drives from KITTI, with knocks made in software.*

![One photo on its way through the network](docs/network.jpg)

*Left: the camera got turned by 2°, and the laser's dots hang beside the two cyclists. Right: the network says how far it turned, and the dots fit again. Below: how it knows. [Step by step](net/README.md)*

**The network with the best scores was cheating.** It did well in every test I had. Then I showed it a black photo, and it still read almost half of every turn up or down. [How I caught it, and what I changed](net/README.md#the-first-one-cheated)

**Try it:** run `./page.sh`, turn the camera yourself, and watch what the network makes of it, live in your browser.

## Does it work on real roads?

<!-- begin last -->
I ran four versions on 19 recorded drives from [KITTI](https://www.cvlibs.net/datasets/kitti/), a public dataset of drives around Karlsruhe, 52 minutes in all. Nobody had looked at these drives before. First nothing was wrong with the camera, so every alarm is a false one. Then I turned the camera by half a degree, in software, and counted how many checks notice.

![Four versions, one dot each with its range](docs/third.svg)

**Do the repaired rules cry wolf less often than my first version?** Yes. On the same roads the first version raised 5.8 more false alarms in ten minutes (3.4 to 9.6).

**Is the network better than the repaired rules?** No. Both raised 2 false alarms in 47 minutes on watch, on different roads. It notices fewer turns of half a degree: 8 fewer of 100 (4 to 12).

The network's file in this repository is newer than the one in the test, because the tested one gives other answers on older processors. On the same 19 roads the newer one raises 3 false alarms instead of 2, and notices 87% of the half-degree turns that matter. [Why it changed](net/README.md#the-same-file-another-answer)

The program is newer too. It no longer believes the GPS unit when it says that the car climbs or falls. On these roads that takes one false alarm away from the version with six fixes, and the others stay as they are. [The car that fell](knock/falling_car.md)
<!-- end last -->

<!-- begin lasttable -->
<details>
<summary>Every number, with its range</summary>

|  | first version | all six fixes | repaired rules | network |
|---|---|---|---|---|
| **Nothing is wrong.** False alarms | **31** in 50 minutes on watch | **2** in 47 minutes on watch | **2** in 47 minutes on watch | **2** in 47 minutes on watch |
| that is, in ten minutes | **6.2** (3.7 to 10.2) | **0.4** (0.0 to 1.5) | **0.4** (0.0 to 1.5) | **0.4** (0.0 to 1.5) |
| Drives with a false alarm | 15 of 19 | 2 of 19 | 2 of 19 | 2 of 19 |
| Checks that read as knocked | 9.5% (5.0 to 17.3) | 0.9% (0.1 to 2.7) | 0.6% (0.0 to 2.3) | 0.5% (0.0 to 1.9) |
| **The camera is 0.5° out**, in any direction. Checks that notice | 88% (85 to 91) | 95% (91 to 97) | 76% (72 to 80) | 72% (67 to 76) |
| The same, without the turns that move the average dot by less than 5 pixels | 88% (84 to 91) | 96% (92 to 99) | 94% (90 to 97) | 86% (81 to 90) |
| **The camera is 0.75° out**, in any direction. Checks that notice | 100% (99 to 100) | 99% (98 to 100) | 97% (95 to 99) | 95% (92 to 97) |
| **The camera is 1° out**, in any direction. Checks that notice | 99% (97 to 100) | 99% (98 to 100) | 99% (98 to 100) | 100% (98 to 100) |
| **The camera is 3° out**, in any direction. Checks that notice | 100% (99 to 100) | 98% (96 to 99) | 99% (98 to 100) | 100% (99 to 100) |
| The camera is 1° out. Checks that correct it to within 0.3° | 82% (71 to 89) | 94% (89 to 97) | 94% (89 to 97) | 83% (72 to 90) |
| **Knocked by 0.5°** in the middle of a minute. The alarm follows on | 32 of 32, 6.4 s later. 10 more were lit already | 41 of 42, 8.7 s later | 33 of 42, 8.7 s later | 35 of 42, 8.7 s later |
| **Knocked by 1°** in the middle of a minute. The alarm follows on | 32 of 32, 5.7 s later. 10 more were lit already | 42 of 42, 7.2 s later | 42 of 42, 7.2 s later | 42 of 42, 5.7 s later |

*In brackets: the range that fits the evidence, in 95 of 100 cases. A check compares the two sensors over 25 scenes, some 7.5 seconds of driving, and two bad ones in a row switch the light on. Of the 366 turns by half a degree, 85 are mostly a tilt and move the average dot by less than 5 pixels. The two newer versions are built to ignore those. In the last two rows a minute counts only if the light was still off when the knock came, so the totals differ, and a version that cries wolf a lot is spared its worst minutes. Some of those knocks hardly move the dots either.*

</details>
<!-- end lasttable -->

[The plan](knock/third_test.md) was written before any of these drives was opened. Every table, drive by drive: [results/README.md](results/README.md).

## How it got there

1. **It cried wolf.** My [first version](monitor/README.md) raised the alarm on 5 of 9 real drives with nothing wrong. A light that cries wolf gets ignored.
2. **A simulator showed why.** On a real road nobody knows exactly how the sensors were mounted. In CARLA I do. It exposed four things that fool the rules, and real roads then showed two more: [what was fooling it](#what-was-fooling-the-rules).
3. **Blind tests kept me honest.** <!-- begin short -->Each version was frozen before it saw the roads it was tested on. In the first test, after four fixes, false alarms fell from 7 to 4 of 15 roads. In the second, after all six, from 4 to 2 of 10. Too few roads to be sure, hence the third test above, with four times as much driving.<!-- end short -->
4. **A network learned the same job**, from photos that nobody labelled. Then I had to stop it from cheating, and from being too sure of itself: [how it learned](net/README.md).
5. **Then I asked it why.** Eight questions, and the cheapest runs that could say no. For six of them I had committed what I expected before the results, and twice I was wrong: [what came out](net/README.md#what-i-asked-afterwards).
6. **One answer was in the data, not in the network.** On one road every network saw a tilt that wasn't there. So did the rules, and they have never learned anything. KITTI's GPS unit claimed that the car was falling at 6 metres per second, and my program believed it: [the car that fell](knock/falling_car.md).
7. **It runs in the car's program**, not in a notebook. ONNX, 8 bits, C++, and a test that the answers are still the same: [into the car](net/README.md#into-the-car).

## What was fooling the rules

<!-- begin causes -->
| What fooled it | How it shows, with nothing wrong | The fix |
|---|---|---|
| **The lidar turns while the car drives.** It sees the left a moment before the photo and the right a moment after, so the dots slide as if the camera had been turned. | Same street, same photos: the sideways reading goes from −0.03° standing still to −0.10° at 120 km/h. | Move every point to where it was at the moment of the photo (`--sweep cw`). At 120 km/h it reads 0.00°. |
| **The last laser ring to hit a wall lands just under its top edge**, never above it. Along a wall every scene is wrong the same way. | 28 of 220 checks read as knocked. | Put the edge half-way to the ring that passed over it (`--place boundary`). Then it is 12 of 220. |
| **A parked car sees one scene 25 times.** The monitor adds up 25 scenes so that their oddities average out, and here nothing does. | 15% of checks read as knocked with one place in the window, 5% with 25. | Count a scene only once the car has moved a metre (`--min-travel 1`). |
| **A few odd scenes can outweigh all the others.** A real knock is wrong in every scene. | Of the 220 checks with the fixes above, 12 still read as knocked. | Let every scene vote, and ignore a reading they don't back (`--min-agreement 5.5`). That leaves 3, and keeps 99% of the real errors found. With all six fixes the cut-off is 4. |
| **Leaves have edges everywhere.** The score adds up the edges under all the dots, so sliding them onto a tree pays, and so does turning more of them into the picture. | This had not come up in the simulator. On the real drives, without this fix, 12% of checks read as knocked. | Count an edge only for how far it stands out from the 15 pixels around it (`--surroundings 15`). That leaves 1%. |
| **A real lidar does not shine from one point.** KITTI's lasers sit 12 or 20 cm above the point the scan is measured from. Seen from there, the ring that passed over a near edge can seem to run below it, and half-way goes the wrong way. | It could not show in CARLA, where every laser is at that point. On the real drives, without this fix, 6% of checks read as knocked. | Measure where each laser sits from the scan itself, and follow the beam from there (`--place beam`). That leaves 1%. What remains of a one-degree error after correcting it falls from 0.15° to 0.11°. |

The 1% at the end is from the 27 drives on which the settings were chosen, so it flatters them. On the ten new drives of the second blind test, 10% of checks read that much with all six fixes, every one of them on two of the ten. After the vote it was 4%.
<!-- end causes -->

**A seventh turned up after the three tests: the GPS unit.** The first fix moves every point by the car's speed, and on one road the unit has the car falling. Rules and network both read that as a tilt. A car goes where its nose points, so the program no longer listens to that number: [the car that fell](knock/falling_car.md).

<details>
<summary>How each fix works, precisely</summary>

- **Sweep.** The lidar turns clockwise once every 0.1 s and faces straight ahead when the camera fires, so a point at azimuth *a* was measured at *t* = −*a* / 2π × 0.1 s. It is turned by the yaw rate × *t* and moved by the velocity × *t*, both from the car's motion sensors. Only the velocity ahead and to the side counts, because a car doesn't leave the road. This runs on the outline points after they are found, because neighbours along a ring are only neighbours in the order the sensor measured them.
- **Edge.** An outline point is the nearer end of a jump in distance between two neighbouring beams. It is moved half-way to where the other beam passed at that same distance.
- **Laser.** To know where the other beam passed, one has to know where it started. While the lidar turns, a laser's beam sweeps out a cone, so all its points satisfy height = *h* + *s* × distance. A straight-line fit gives *h*, how high the laser sits, and *s*, how steeply it points. <!-- begin cone -->In one scan from each of the 27 real drives seen by then, all 1,728 lasers fit such a line to within 3 mm.<!-- end cone --> In CARLA *h* is zero, and this changes nothing.
- **Movement.** A frame enters the 25-frame window only if the car has travelled at least a metre since the last one that did.
- **Vote.** What each scene gains from the suggested calibration is divided by that scene's own scale, so a busy scene counts no more than an empty one. The scale is what its points would earn on average ground; the version with four fixes used the two scores added up. The vote is the mean gain divided by its standard error. Below the cut-off, a check neither raises nor clears the alarm.
- **Surroundings.** The score is a sum over the outline points inside the picture, so it can be raised by finding texture, or by turning more points into the picture. Now every pixel of the edge map has the average of the square around it taken away. A point dropped at random then earns nothing on average, the same as a point outside the picture. A point that is both an upright and a level outline takes the average of the two maps, because taking the larger would pay for chance again.
- **Chance.** Zero now means "no better than chance", and that needed one more rule. Away from its peak the new score is flat, so after a knock of 5° the search ended anywhere, no scene backed it, and the monitor stayed silent. Now the calibration in use has to beat chance as well: its mean score over the scenes, divided by the standard error, must reach the same cut-off as the vote. If it does not, that counts as a knock whatever the search found. Only then does a second search look further away for the correction (`--wide-gamma 0.9`), on the old score, which can be felt from afar. It cannot raise an alarm by itself. <!-- begin big -->There is a price: on the 27 real drives seen by then, 94% to 98% of checks notice a knock of 2° to 10° in a random direction. With the first monitor it was 99% to 100%. Turned straight left, right, up or down by 2°, the camera slips past far more often: only 68% to 80% of checks notice. Kerbs and roofs slide along themselves in a sideways turn, posts when it turns up or down, so half of the edges still fit. Looking further away at every check brings that back to 94% to 98% (`--look-further always`).<!-- end big -->

</details>

## How the simulator answers the question

![A simulated street at 86 km/h with laser dots drawn on it, as recorded and corrected, side by side](docs/film/speed.gif)

*86 km/h, shown at half speed. Nothing is wrong with the camera. On the left the dots slide off the mailbox and the cabinet only because the car is moving. On the right that motion is taken out.*

**The lidar really turns.** CARLA's lidar can take a whole turn in one instant, which would hide the very effect I was after. So the recorder moves the sensors forward a thousandth of a second at a time while the beam goes round, and joins the slices into one scan.

**Only one thing changes at a time.** Photos and laser sweeps are recorded in two passes over exactly the same spots, 4 m apart. One set of photos is then paired with sweeps taken at 0, 30, 60, 90 and 120 km/h. The street, the light and the camera are identical, so any difference in the reading is down to speed.

**The truth is known, and checked.** The camera's mount is exact because I set it. To be sure the exported files say the same, the laser points are projected with them and compared with the distances CARLA itself reports behind each pixel. Over the whole picture, the shift that fits best is never more than a quarter of a pixel, or 0.02°. Towards the left or right rim it is up to half a pixel: see [results/geometry](results/geometry).

**The recordings look like KITTI's.** Same folder layout, same picture size and lens, same 64 beams. The monitor reads simulated and real drives with the same code.

## How the tests were kept fair

- The drives were picked by rules that read nothing but each drive's number, its length and how far the car goes: [knock/pick_kitti_drives.py](knock/pick_kitti_drives.py). The third test takes every long drive that was left, so there was nothing to pick.
- Before each test, the program, its settings and the list of drives were committed, and none of the three changed until the test was over. The tags `frozen-1`, `frozen-2` and `frozen-3` mark the three moments.
- How the third test's results get counted did improve while it was running, before anyone had opened one. [The plan](knock/third_test.md) lists every such change.
- After a test its drives count as seen. They may teach the next version, but they can't test it any more.
- A new drive can still go down an old street, so I checked by GPS. <!-- begin new -->18 of the 19 drives of the third test never come within 20 metres of a street that had been used before. The last one does for 1% of its photos.<!-- end new --> [knock/overlap.py](knock/overlap.py)
- The raw results of the third test were committed before anyone read them.
- The tables, the charts and the test results are written by [a script](tools/summarise.py) from the result files. CI runs it again and fails if anything differs.

## What it still can't do

- **It still cries wolf too often.** Two false alarms in 47 minutes are two or three in an hour, and nobody trusts such a light for long. To show that it does better than one an hour takes about four hours without a false alarm.
- **It has never felt a real knock.** The drives are real, but I turn the camera in software, by an angle I know. A real knock can also bend, shift or blur the camera.
- **It waits for the car to move.** A knock on a parked car is only noticed once the car has driven some 20 metres.
- **It needs the car's speed**, to take the car's own motion out of the lidar's scan. Here that comes from KITTI's GPS unit, and between tall houses it can be [badly wrong](knock/falling_car.md). Wheel speeds would be better, or the laser itself, but I haven't built either in.
- **It only looks for turning.** A camera that slides instead either passes for a turned one or goes unnoticed. In a quick try with the rules on three drives, 10 cm to the side read as 0.25° to 0.3°, below the alarm limit of 0.4°, and 20 cm as 0.6°.
- **All real roads here are KITTI's**: one car, around Karlsruhe, dry and by day. Another car, night and rain are the next test, not a footnote.
- **CARLA is cleaner than the world.** No traffic, no vibration, and leaves that do not move. The simulator was good for finding causes. The real drives are the evidence.

## Run it

The monitor, on any drive from [KITTI](https://www.cvlibs.net/datasets/kitti/raw_data.php). First by rules, then with the network:

```bash
cmake -S monitor -B monitor/build -DCDM_NETWORK=ON && cmake --build monitor/build -j
monitor/scripts/get_kitti.sh data 2011_09_26_drive_0005
D=data/2011_09_26/2011_09_26_drive_0005_sync
monitor/build/cdm monitor --drive $D $(cat knock/repaired_settings.txt) --out rules.csv
monitor/build/cdm network --drive $D $(cat knock/network_settings.txt) --out network.csv
```

Add `--knock 0,2,0 --knock-frame 80` to turn the camera by 2° half-way. `-DCDM_NETWORK=ON` fetches ONNX Runtime. Without it the program has no network and needs only Eigen.

The tests: `ctest --test-dir monitor/build` for the program, `pytest tests` for the rest. One of them checks on your own processor that the 8-bit network still answers like PyTorch.

To train the network yourself, see [net/README.md](net/README.md#do-it-again). The simulator part needs [CARLA 0.9.16](https://github.com/carla-simulator/carla/releases/tag/0.9.16), Python 3.12 and a graphics card. It was recorded on a laptop with 4 GB of video memory.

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
| [monitor/](monitor/) | the C++ program, with tests. The first version was brought in as it was, and each change to it is one commit after that |
| [net/](net/) | the network: examples, model, losses, training, exam, cheating test, export |
| [tests/](tests/) | the network's labels and losses, the statistics behind the ranges, the simulator's geometry |
| [knock/record.py](knock/record.py) | drives a street in CARLA and saves it in KITTI's layout |
| [knock/geometry.py](knock/geometry.py) | the frames, poses and routes behind it, tested without CARLA |
| [knock/measure.py](knock/measure.py) | runs every experiment |
| [knock/gps.py](knock/gps.py) | checks the car's speed against its own nose, and against the laser |
| [results/](results/) | the CSV file behind every number |
| [docs/](docs/) | the interactive page |

## Data and licences

The code is under the MIT licence. The simulated pictures show [CARLA](https://github.com/carla-simulator/carla)'s own towns, which are shared under CC-BY (Dosovitskiy et al., *CARLA: An Open Urban Driving Simulator*, CoRL 2017). The network's weights and the pictures of real roads are made from the [KITTI dataset](https://www.cvlibs.net/datasets/kitti/), © Karlsruhe Institute of Technology and Toyota Technological Institute at Chicago, under [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/): non-commercial use only. The method follows Levinson and Thrun, *Automatic Online Calibration of Cameras and Lasers* (RSS 2013).
