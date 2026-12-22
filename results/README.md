# Every result

Written by `tools/summarise.py` from the CSV files in this folder.

- before: the first monitor's own settings
- four fixes: `--sweep cw --min-travel 1 --place boundary --min-agreement 5.5`

## First blind test: fifteen KITTI drives

|  | before | four fixes |
|---|---|---|
| Nothing is wrong. **Does the alarm go off?** | **on 7 of 15 drives** | **on 4 of 15 drives** |
| Nothing is wrong. Single checks that read as knocked | 68 of 224 (30%) | 20 of 176 (11%) |
| The camera is 0.5° out. Is the window flagged? | 193 of 224 (86%) | 158 of 176 (90%) |
| The camera is 0.75° out. Is the window flagged? | 223 of 224 (100%) | 163 of 176 (93%) |
| The camera is 1° out. Is the window flagged? | 224 of 224 (100%) | 169 of 176 (96%) |
| The camera is 1° out. Is it corrected to within 0.3°? | 120 of 224 (54%) | 123 of 176 (70%) |
| Knocked by 0.5° half-way, on drives without a false alarm. Does the alarm follow? | 5 of 8, 4.8 s later | 3 of 8, 8.5 s later |
| Knocked by 1° half-way, on drives without a false alarm. Does the alarm follow? | 5 of 8, 5.5 s later | 3 of 8, 8.7 s later |
| The same, only where the window has time to fill with scenes from after the knock | 8 of 8 | 6 of 6 |

| drive | before | four fixes |
|---|---|---|
| 2011_09_26 0001 | quiet, 0 of 3 checks bad | quiet, 0 of 3 checks bad |
| 2011_09_26 0014 | **false alarm**, 8 of 17 checks bad | **false alarm**, 3 of 17 checks bad |
| 2011_09_26 0017 | quiet, 0 of 3 checks bad | no check: the car hardly moved |
| 2011_09_26 0019 | **false alarm**, 5 of 28 checks bad | quiet, 0 of 23 checks bad |
| 2011_09_26 0023 | quiet, 0 of 27 checks bad | quiet, 0 of 27 checks bad |
| 2011_09_26 0028 | **false alarm**, 7 of 24 checks bad | **false alarm**, 3 of 24 checks bad |
| 2011_09_26 0029 | **false alarm**, 14 of 24 checks bad | **false alarm**, 4 of 18 checks bad |
| 2011_09_26 0032 | **false alarm**, 12 of 22 checks bad | **false alarm**, 10 of 22 checks bad |
| 2011_09_26 0035 | quiet, 0 of 4 checks bad | quiet, 0 of 3 checks bad |
| 2011_09_26 0039 | quiet, 0 of 22 checks bad | quiet, 0 of 22 checks bad |
| 2011_09_26 0046 | quiet, 0 of 4 checks bad | quiet, 0 of 3 checks bad |
| 2011_09_26 0051 | **false alarm**, 20 of 25 checks bad | quiet, 0 of 13 checks bad |
| 2011_09_28 0001 | **false alarm**, 2 of 3 checks bad | quiet, 0 of 1 checks bad |
| 2011_09_28 0016 | quiet, 0 of 8 checks bad | no check: the car hardly moved |
| 2011_09_28 0021 | quiet, 0 of 10 checks bad | no check: the car hardly moved |

## Simulator: the sideways reading at five speeds

The camera is mounted perfectly and the photos are the same at every speed, so every reading should be zero.

|  | 0 km/h | 30 km/h | 60 km/h | 90 km/h | 120 km/h |
|---|---|---|---|---|---|
| Town01, recorded | −0.025° | −0.062° | −0.075° | −0.100° | −0.125° |
| Town01, corrected | −0.025° | 0.000° | 0.000° | 0.000° | 0.000° |
| Town02, recorded | −0.025° | −0.075° | −0.075° | −0.100° | −0.075° |
| Town02, corrected | −0.025° | −0.013° | 0.000° | 0.000° | 0.000° |
| Town03, recorded | 0.000° | −0.050° | −0.075° | −0.100° | −0.100° |
| Town03, corrected | 0.000° | 0.000° | 0.000° | 0.000° | +0.013° |
| Town04, recorded | −0.050° | −0.075° | −0.100° | −0.113° | −0.125° |
| Town04, corrected | −0.050° | −0.025° | −0.013° | −0.013° | 0.000° |
| Town05, recorded | 0.000° | −0.025° | −0.075° | −0.100° | −0.100° |
| Town05, corrected | 0.000° | 0.000° | +0.025° | 0.000° | +0.025° |
| **middle town, recorded** | −0.025° | −0.062° | −0.075° | −0.100° | −0.100° |
| **middle town, corrected** | −0.025° | 0.000° | 0.000° | 0.000° | 0.000° |

## Simulator: where an outline point is placed

On the last lidar beam that hit, or half-way to the one that missed. 60 km/h, sweep corrected, nothing wrong.

|  | tilt read, last hit | tilt read, half-way | healthy windows misread, last hit | half-way |
|---|---|---|---|---|
| Town01 | +0.12° | −0.05° | 0 of 44 (0%) | 0 of 44 (0%) |
| Town02 | +0.03° | −0.05° | 5 of 44 (11%) | 0 of 44 (0%) |
| Town03 | +0.03° | −0.10° | 1 of 44 (2%) | 0 of 44 (0%) |
| Town04 | +0.25° | +0.05° | 11 of 44 (25%) | 2 of 44 (5%) |
| Town05 | +0.12° | −0.03° | 11 of 44 (25%) | 10 of 44 (23%) |
| **all** |  |  | 28 of 220 (13%) | 12 of 220 (5%) |

## The vote between scenes

| windows | flagged without the vote | flagged with it (cut-off 5.5) |
|---|---|---|
| simulator, nothing wrong | 12 of 220 (5%) | 3 of 220 (1%) |
| simulator, 0.5° added | 207 of 220 (94%) | 203 of 220 (92%) |
| simulator, 0.75° or 1° added | 440 of 440 (100%) | 436 of 440 (99%) |
| real development drives, nothing wrong | 9 of 88 (10%) | 3 of 88 (3%) |
| real development drives, 0.5° to 1° added | 513 of 528 (97%) | 498 of 528 (94%) |

## Simulator: how many different places the window holds

Standing still, outline half-way, nothing wrong.

| different places in the window | healthy windows misread as knocked |
|---|---|
| 1 (a parked car) | 37 of 240 (15%) |
| 3 | 33 of 240 (14%) |
| 5 | 27 of 240 (11%) |
| 10 | 20 of 235 (9%) |
| 25 | 11 of 220 (5%) |

## Simulator: the camera itself knocked, night, and rain

At 60 km/h. The knock comes after 480 m, in a random direction from a fixed seed.

| street | monitor | towns with a false alarm | healthy checks misread | knock found |
|---|---|---|---|---|
| clear noon, nothing wrong | before | 3 of 5 | 32 of 220 (15%) | no knock to find |
| clear noon, nothing wrong | four fixes | 1 of 5 | 3 of 220 (1%) | no knock to find |
| camera turned by 0.5° half-way | before | 3 of 5 | 24 of 100 (24%) | 2 of 5, after 246 m (56 to 436) |
| camera turned by 0.5° half-way | four fixes | 1 of 5 | 3 of 100 (3%) | 4 of 5, after 116 m (96 to 116) |
| camera turned by 1° half-way | before | 3 of 5 | 24 of 100 (24%) | 2 of 5, after 66 m (56 to 76) |
| camera turned by 1° half-way | four fixes | 0 of 5 | 2 of 100 (2%) | 5 of 5, after 116 m (36 to 116) |
| night, nothing wrong | before | 3 of 5 | 17 of 220 (8%) | no knock to find |
| night, nothing wrong | four fixes | 1 of 5 | 3 of 220 (1%) | no knock to find |
| heavy rain, nothing wrong | before | 1 of 5 | 11 of 220 (5%) | no knock to find |
| heavy rain, nothing wrong | four fixes | 1 of 5 | 2 of 220 (1%) | no knock to find |
