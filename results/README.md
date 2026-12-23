# Every result

Written by `tools/summarise.py` from the CSV files in this folder. A window is the 25 scenes that one check looks at.

- before: the first monitor's own settings
- four fixes: `--sweep cw --min-travel 1 --place boundary --min-agreement 5.5`
- all six fixes: `--sweep cw --min-travel 1 --place beam --surroundings 15 --wide-gamma 0.9 --min-agreement 4`

## Third blind test: 19 KITTI drives, 52 minutes

Planned in [knock/third_test.md](../knock/third_test.md) before any of the drives was opened. The numbers in brackets are the 95% range: the wider one of what comes out when whole drives are drawn at random again and again, and of the exact range for that few separate tries. A check counts as a second and a half on watch.

The network's file in this repository is newer than the one in the test, because the tested one gives other answers on older processors. On the same 19 roads the newer one raises 3 false alarms instead of 2, and notices 87% of the half-degree turns that matter. [Why it changed](../net/README.md#the-same-file-another-answer)

The program is newer too. It no longer believes the GPS unit when it says that the car climbs or falls. On these roads that takes one false alarm away from the version with six fixes, and the others stay as they are. [The car that fell](../knock/falling_car.md)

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

### Turned straight along one axis, by 2°

| 2° exactly | first version | all six fixes | repaired rules | network |
|---|---|---|---|---|
| left | 99% (98 to 100) | 84% (79 to 89) | 99% (97 to 100) | 100% (99 to 100) |
| right | 98% (96 to 99) | 82% (77 to 87) | 98% (96 to 99) | 100% (99 to 100) |
| up | 99% (97 to 100) | 62% (52 to 71) | 93% (89 to 97) | 100% (99 to 100) |
| down | 100% (98 to 100) | 79% (74 to 85) | 97% (94 to 99) | 100% (99 to 100) |
| tilted | 99% (98 to 100) | 98% (96 to 99) | 99% (97 to 100) | 100% (98 to 100) |

### How many bad checks in a row before the light goes on

| The light needs | first version | all six fixes | repaired rules | network |
|---|---|---|---|---|
| 2 bad checks in a row | 6.2 false in ten minutes; 0.5° found 100% after 6 s; 1° found 100% after 6 s | 0.4 false in ten minutes; 0.5° found 98% after 9 s; 1° found 100% after 7 s | 0.4 false in ten minutes; 0.5° found 79% after 9 s; 1° found 100% after 7 s | 0.4 false in ten minutes; 0.5° found 83% after 9 s; 1° found 100% after 6 s |
| 3 bad checks in a row | 4.4 false in ten minutes; 0.5° found 100% after 7 s; 1° found 100% after 7 s | 0.4 false in ten minutes; 0.5° found 98% after 10 s; 1° found 100% after 9 s | 0.2 false in ten minutes; 0.5° found 79% after 10 s; 1° found 100% after 9 s | 0.4 false in ten minutes; 0.5° found 74% after 10 s; 1° found 100% after 7 s |
| 4 bad checks in a row | 3.0 false in ten minutes; 0.5° found 97% after 9 s; 1° found 100% after 9 s | 0.4 false in ten minutes; 0.5° found 98% after 12 s; 1° found 100% after 10 s | 0.2 false in ten minutes; 0.5° found 79% after 12 s; 1° found 100% after 10 s | 0.2 false in ten minutes; 0.5° found 69% after 12 s; 1° found 100% after 9 s |
| 6 bad checks in a row | 1.6 false in ten minutes; 0.5° found 92% after 12 s; 1° found 100% after 12 s | 0.2 false in ten minutes; 0.5° found 90% after 15 s; 1° found 100% after 13 s | 0.2 false in ten minutes; 0.5° found 74% after 15 s; 1° found 100% after 14 s | 0.0 false in ten minutes; 0.5° found 64% after 15 s; 1° found 100% after 12 s |

### Is the network's give or take true?

| One photo, nothing wrong | it typically reads | inside its give or take, should be 68% | inside twice as much, should be 95% |
|---|---|---|---|
| up or down | 0.07° | 57% (52 to 62) | 87% (84 to 90) |
| sideways | 0.06° | 68% (63 to 72) | 94% (91 to 96) |
| tilt | 0.19° | 68% (63 to 73) | 94% (92 to 96) |

| A whole check of 25 photos, nothing wrong | inside its give or take, should be 68% | inside twice as much, should be 95% |
|---|---|---|
| as the network says it | 26% (22 to 31) | 49% (44 to 54) |
| 3.42 times as wide | 71% (66 to 76) | 95% (92 to 97) |

### Do both lean the same way on the same day?

| Nothing is wrong. Read as turned to the right by, on average | drives | repaired rules | network |
|---|---|---|---|
| 2011-09-26 | 8 | +0.07°, 8 of 8 to the right | +0.04°, 7 of 8 to the right |
| 2011-09-29 | 1 | +0.04°, 1 of 1 to the right | −0.01°, 0 of 1 to the right |
| 2011-09-30 | 6 | 0.00°, 3 of 6 to the right | −0.03°, 0 of 6 to the right |
| 2011-10-03 | 4 | +0.03°, 4 of 4 to the right | +0.01°, 2 of 4 to the right |

### Drive by drive

| drive | minutes | first version | all six fixes | repaired rules | network |
|---|---|---|---|---|---|
| 2011_09_26 0022 | 1.3 | **2 false**, 8 of 49 bad | 1 of 46 bad | 0 of 46 bad | 0 of 46 bad |
| 2011_09_26 0036 | 1.3 | **4 false**, 19 of 49 bad | 0 of 47 bad | 0 of 47 bad | **1 false**, 3 of 47 bad |
| 2011_09_26 0061 | 1.2 | **1 false**, 7 of 43 bad | 0 of 41 bad | 0 of 41 bad | 0 of 41 bad |
| 2011_09_26 0064 | 0.9 | 0 of 34 bad | 0 of 33 bad | 0 of 33 bad | 0 of 33 bad |
| 2011_09_26 0086 | 1.2 | **3 false**, 12 of 43 bad | 0 of 32 bad | 0 of 32 bad | **1 false**, 5 of 32 bad |
| 2011_09_26 0087 | 1.2 | **1 false**, 4 of 44 bad | 2 of 37 bad | 0 of 37 bad | 1 of 37 bad |
| 2011_09_26 0101 | 1.6 | **1 false**, 4 of 58 bad | 0 of 52 bad | **1 false**, 2 of 52 bad | 0 of 52 bad |
| 2011_09_26 0117 | 1.1 | **1 false**, 3 of 40 bad | 0 of 35 bad | 0 of 35 bad | 0 of 35 bad |
| 2011_09_29 0071 | 1.8 | 0 of 66 bad | 0 of 33 bad | 0 of 33 bad | 0 of 33 bad |
| 2011_09_30 0018 | 4.6 | 1 of 180 bad | 0 of 172 bad | 0 of 172 bad | 0 of 172 bad |
| 2011_09_30 0020 | 1.8 | **1 false**, 7 of 69 bad | 0 of 69 bad | 0 of 69 bad | 0 of 69 bad |
| 2011_09_30 0027 | 1.8 | **1 false**, 6 of 69 bad | 0 of 59 bad | 0 of 59 bad | 0 of 59 bad |
| 2011_09_30 0028 | 8.6 | **2 false**, 8 of 341 bad | **1 false**, 4 of 330 bad | 0 of 330 bad | 0 of 330 bad |
| 2011_09_30 0033 | 2.7 | **2 false**, 17 of 102 bad | 0 of 102 bad | 0 of 102 bad | 0 of 102 bad |
| 2011_09_30 0034 | 2.0 | 1 of 77 bad | 0 of 69 bad | 0 of 69 bad | 1 of 69 bad |
| 2011_10_03 0027 | 7.6 | **1 false**, 2 of 299 bad | 0 of 293 bad | 0 of 293 bad | 0 of 293 bad |
| 2011_10_03 0034 | 7.8 | **6 false**, 29 of 307 bad | 1 of 306 bad | 1 of 306 bad | 0 of 306 bad |
| 2011_10_03 0042 | 1.9 | **3 false**, 44 of 74 bad | **1 false**, 9 of 74 bad | **1 false**, 9 of 74 bad | 0 of 74 bad |
| 2011_10_03 0047 | 1.4 | **2 false**, 17 of 51 bad | 0 of 47 bad | 0 of 47 bad | 0 of 47 bad |

### With the bar at other heights

Worked out after the results were read. 5 pixels is the height that was tested.

| The bar | repaired rules | network | both have to say so |
|---|---|---|---|
| 3 pixels | 5 false alarms, notices 100% | 20 false alarms, notices 99% | 2 false alarms, notices 99% |
| 3.5 pixels | 3 false alarms, notices 100% | 12 false alarms, notices 98% | 1 false alarm, notices 98% |
| 4 pixels | 2 false alarms, notices 100% | 9 false alarms, notices 96% | 1 false alarm, notices 96% |
| 4.5 pixels | 2 false alarms, notices 98% | 4 false alarms, notices 93% | 0 false alarms, notices 92% |
| **5 pixels**, as tested | 2 false alarms, notices 94% | 2 false alarms, notices 86% | 0 false alarms, notices 85% |
| 5.5 pixels | 2 false alarms, notices 84% | 1 false alarm, notices 75% | 0 false alarms, notices 68% |
| 6 pixels | 2 false alarms, notices 71% | 1 false alarm, notices 60% | 0 false alarms, notices 52% |

## Dress rehearsal for the third test

The same runs on the ten drives of the second test, to try out the whole machinery. No blind test: these drives had been looked at when the repaired rules and the network were made. 

|  | first version | all six fixes | repaired rules | network |
|---|---|---|---|---|
| **Nothing is wrong.** False alarms | **8** in 5 minutes on watch | **2** in 4 minutes on watch | **0** in 4 minutes on watch | **0** in 4 minutes on watch |
| that is, in ten minutes | **16.4** (4.3 to 32.3) | **4.6** (0.0 to 16.6) | **0.0** (0.0 to 8.5) | **0.0** (0.0 to 8.5) |
| Drives with a false alarm | 4 of 10 | 2 of 10 | 0 of 10 | 0 of 10 |
| Checks that read as knocked | 19.0% (5.7 to 36.5) | 4.0% (0.0 to 19.7) | 0.6% (0.0 to 15.3) | 0.0% (0.0 to 10.3) |
| **The camera is 0.5° out**, in any direction. Checks that notice | 82% (67 to 92) | 95% (83 to 100) | 82% (67 to 93) | 78% (62 to 90) |
| The same, without the turns that move the average dot by less than 5 pixels | 81% (65 to 92) | 97% (85 to 100) | 94% (80 to 100) | 88% (73 to 100) |
| **The camera is 0.75° out**, in any direction. Checks that notice | 100% (92 to 100) | 100% (91 to 100) | 98% (87 to 100) | 98% (87 to 100) |
| **The camera is 1° out**, in any direction. Checks that notice | 98% (88 to 100) | 100% (91 to 100) | 100% (91 to 100) | 100% (91 to 100) |
| **The camera is 3° out**, in any direction. Checks that notice | 100% (92 to 100) | 100% (91 to 100) | 100% (91 to 100) | 100% (91 to 100) |
| The camera is 1° out. Checks that correct it to within 0.3° | 80% (65 to 92) | 82% (63 to 100) | 82% (63 to 100) | 78% (60 to 93) |

### Turned straight along one axis, by 2°

| 2° exactly | first version | all six fixes | repaired rules | network |
|---|---|---|---|---|
| left | 98% (88 to 100) | 68% (51 to 81) | 98% (87 to 100) | 100% (91 to 100) |
| right | 100% (92 to 100) | 68% (51 to 81) | 98% (87 to 100) | 100% (91 to 100) |
| up | 95% (85 to 100) | 62% (46 to 77) | 95% (83 to 100) | 100% (91 to 100) |
| down | 100% (92 to 100) | 68% (51 to 81) | 100% (91 to 100) | 100% (91 to 100) |
| tilted | 100% (92 to 100) | 95% (83 to 100) | 95% (83 to 100) | 100% (91 to 100) |

### How many bad checks in a row before the light goes on

| The light needs | first version | all six fixes | repaired rules | network |
|---|---|---|---|---|
| 2 bad checks in a row | 16.4 false in ten minutes | 4.6 false in ten minutes | 0.0 false in ten minutes | 0.0 false in ten minutes |
| 3 bad checks in a row | 14.4 false in ten minutes | 2.3 false in ten minutes | 0.0 false in ten minutes | 0.0 false in ten minutes |
| 4 bad checks in a row | 10.3 false in ten minutes | 2.3 false in ten minutes | 0.0 false in ten minutes | 0.0 false in ten minutes |
| 6 bad checks in a row | 4.1 false in ten minutes | 0.0 false in ten minutes | 0.0 false in ten minutes | 0.0 false in ten minutes |

### Is the network's give or take true?

| One photo, nothing wrong | it typically reads | inside its give or take, should be 68% | inside twice as much, should be 95% |
|---|---|---|---|
| up or down | 0.05° | 66% (49 to 79) | 93% (81 to 99) |
| sideways | 0.06° | 68% (51 to 81) | 94% (81 to 99) |
| tilt | 0.19° | 62% (44 to 75) | 94% (81 to 99) |

| A whole check of 25 photos, nothing wrong | inside its give or take, should be 68% | inside twice as much, should be 95% |
|---|---|---|
| as the network says it | 23% (11 to 41) | 46% (30 to 65) |
| 3.42 times as wide | 67% (46 to 80) | 97% (80 to 100) |

### Do both lean the same way on the same day?

| Nothing is wrong. Read as turned to the right by, on average | drives | repaired rules | network |
|---|---|---|---|
| 2011-09-26 | 9 | +0.07°, 9 of 9 to the right | +0.05°, 9 of 9 to the right |
| 2011-09-29 | 1 | −0.02°, 0 of 1 to the right | −0.01°, 0 of 1 to the right |

### Drive by drive

| drive | minutes | first version | all six fixes | repaired rules | network |
|---|---|---|---|---|---|
| 2011_09_26 0059 | 0.6 | 0 of 21 bad | 0 of 17 bad | 0 of 17 bad | 0 of 17 bad |
| 2011_09_26 0070 | 0.7 | **3 false**, 11 of 24 bad | **1 false**, 2 of 23 bad | 1 of 23 bad | 0 of 23 bad |
| 2011_09_26 0084 | 0.6 | 1 of 21 bad | 0 of 16 bad | 0 of 16 bad | 0 of 16 bad |
| 2011_09_26 0091 | 0.6 | **1 false**, 3 of 18 bad | 0 of 18 bad | 0 of 18 bad | 0 of 18 bad |
| 2011_09_26 0093 | 0.7 | 0 of 25 bad | **1 false**, 5 of 24 bad | 0 of 24 bad | 0 of 24 bad |
| 2011_09_26 0095 | 0.4 | 0 of 14 bad | 0 of 14 bad | 0 of 14 bad | 0 of 14 bad |
| 2011_09_26 0096 | 0.8 | **2 false**, 13 of 27 bad | 0 of 23 bad | 0 of 23 bad | 0 of 23 bad |
| 2011_09_26 0104 | 0.5 | 0 of 16 bad | 0 of 16 bad | 0 of 16 bad | 0 of 16 bad |
| 2011_09_26 0106 | 0.4 | 0 of 11 bad | 0 of 7 bad | 0 of 7 bad | 0 of 7 bad |
| 2011_09_29 0004 | 0.6 | **2 false**, 9 of 18 bad | 0 of 16 bad | 0 of 16 bad | 0 of 16 bad |

## Second blind test: ten KITTI drives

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

| drive | before | four fixes | all six fixes |
|---|---|---|---|
| 2011_09_26 0059 | quiet, 0 of 21 checks bad | quiet, 0 of 17 checks bad | quiet, 0 of 17 checks bad |
| 2011_09_26 0070 | **false alarm**, 11 of 24 checks bad | **false alarm**, 6 of 23 checks bad | **false alarm**, 2 of 23 checks bad |
| 2011_09_26 0084 | quiet, 1 of 21 checks bad | quiet, 0 of 16 checks bad | quiet, 0 of 16 checks bad |
| 2011_09_26 0091 | **false alarm**, 3 of 18 checks bad | quiet, 1 of 18 checks bad | quiet, 0 of 18 checks bad |
| 2011_09_26 0093 | quiet, 0 of 25 checks bad | **false alarm**, 15 of 24 checks bad | **false alarm**, 5 of 24 checks bad |
| 2011_09_26 0095 | quiet, 0 of 14 checks bad | quiet, 0 of 14 checks bad | quiet, 0 of 14 checks bad |
| 2011_09_26 0096 | **false alarm**, 13 of 27 checks bad | quiet, 0 of 23 checks bad | quiet, 0 of 23 checks bad |
| 2011_09_26 0104 | quiet, 0 of 16 checks bad | quiet, 0 of 16 checks bad | quiet, 0 of 16 checks bad |
| 2011_09_26 0106 | quiet, 0 of 11 checks bad | quiet, 0 of 7 checks bad | quiet, 0 of 7 checks bad |
| 2011_09_29 0004 | **false alarm**, 9 of 18 checks bad | **false alarm**, 6 of 16 checks bad | quiet, 0 of 16 checks bad |

## The two false alarms that are left

Run after the test, to explain them and not to choose anything.

| drive | all six fixes | the same with every edge on the last ring that hit (`--place hit`) |
|---|---|---|
| 2011_09_26 0070 | **false alarm**, 2 of 23 checks bad | quiet, 0 of 23 checks bad |
| 2011_09_26 0093 | **false alarm**, 5 of 24 checks bad | **false alarm**, 6 of 24 checks bad |

For the one on 0093 the reason turned up much later. The GPS unit says there that the car is falling, and the program believed it: [the car that fell](../knock/falling_car.md).

## First blind test: fifteen KITTI drives

|  | before | four fixes |
|---|---|---|
| Nothing is wrong. **Does the alarm go off?** | **on 7 of 15 drives** | **on 4 of 15 drives** |
| Nothing is wrong. Checks that read as knocked | 68 of 224 (30%) | 20 of 176 (11%) |
| The camera is 0.5° out. Checks that notice | 193 of 224 (86%) | 158 of 176 (90%) |
| The camera is 0.75° out. Checks that notice | 223 of 224 (100%) | 163 of 176 (93%) |
| The camera is 1° out. Checks that notice | 224 of 224 (100%) | 169 of 176 (96%) |
| The camera is 1° out. Checks that correct it to within 0.3° | 120 of 224 (54%) | 123 of 176 (70%) |
| Knocked by 0.5° half-way down a drive without a false alarm. Does the alarm follow? | 5 of 8, 4.8 s later | 3 of 8, 8.5 s later |
| Knocked by 1° half-way down a drive without a false alarm. Does the alarm follow? | 5 of 8, 5.5 s later | 3 of 8, 8.7 s later |
| Both together, counting only drives that go on long enough for 25 scenes after the knock | 8 of 8 | 6 of 6 |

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

## What the two later fixes add

The final settings on the 27 real drives seen before the second blind test, then without one of the two. Every reading of 0.4° or more counts here, whether or not the scenes back it, and there is no second search.

|  | healthy windows misread | largest healthy reading | 1° errors corrected to within 0.3° | typically left over |
|---|---|---|---|---|
| everything | 3 of 264 (1%) | 0.5° | 238 of 264 (90%) | 0.11° |
| edges need not stand out from their surroundings | 31 of 264 (12%) | 3.9° | 193 of 264 (73%) | 0.14° |
| beams not traced from their own laser | 16 of 264 (6%) | 1.1° | 220 of 264 (83%) | 0.15° |

The 1% at the end is from the 27 drives on which the settings were chosen, so it flatters them. On the ten new drives of the second blind test, 10% of checks read that much with all six fixes, every one of them on two of the ten. After the vote it was 4%.

## Big knocks

Far larger than any the settings were chosen on, on the same 27 real drives, each in a random direction. One check each.

| knock | flagged, before | flagged, all six fixes | corrected to within 0.3°, before | corrected to within 0.3°, all six fixes |
|---|---|---|---|---|
| 2° | 362 of 366 (99%) | 252 of 264 (95%) | 154 of 366 (42%) | 160 of 264 (61%) |
| 3° | 362 of 366 (99%) | 247 of 264 (94%) | 102 of 366 (28%) | 123 of 264 (47%) |
| 5° | 365 of 366 (100%) | 256 of 264 (97%) | 67 of 366 (18%) | 85 of 264 (32%) |
| 10° | 365 of 366 (100%) | 260 of 264 (98%) | 27 of 366 (7%) | 44 of 264 (17%) |

## Knocks straight along one axis

On all 37 real drives seen by now. Random directions had hidden a weak spot: turned straight sideways, up or down, the camera could slip past the six fixes. The last column has two repairs, `--sweep cw --min-travel 1 --place beam --surroundings 15 --wide-gamma 0.9 --min-agreement 4 --look-further always --measure dots`.

|  | before | all six fixes | repaired |
|---|---|---|---|
| Nothing is wrong. Drives with a false alarm | 16 of 37 | 2 of 29 | 0 of 29 |
| Nothing is wrong. Checks that read as knocked | 138 of 561 (25%) | 7 of 435 (2%) | 1 of 435 (0%) |
| The camera is 2° to the left. Checks that notice | 558 of 561 (99%) | 337 of 435 (77%) | 425 of 435 (98%) |
| The camera is 2° to the right. Checks that notice | 555 of 561 (99%) | 344 of 435 (79%) | 425 of 435 (98%) |
| The camera is 2° up. Checks that notice | 548 of 561 (98%) | 297 of 435 (68%) | 411 of 435 (94%) |
| The camera is 2° down. Checks that notice | 557 of 561 (99%) | 346 of 435 (80%) | 409 of 435 (94%) |
| The camera is tilted by 2°. Checks that notice | 548 of 561 (98%) | 408 of 435 (94%) | 421 of 435 (97%) |

The second repair: one degree of tilt moves the average dot on KITTI's photo by 6.5 pixels, one degree sideways by 16. The same healthy checks, judged by the angle or by the dots. 0.4° in the middle of the photo are 5 pixels.

| a check counts as bad when the camera reads | healthy checks | drives with a false alarm |
|---|---|---|
| turned by 0.4° or more | 7 of 435 (2%) | 2 of 29 |
| average dot 4 pixels off or more | 1 of 435 (0%) | 0 of 29 |
| average dot 5 pixels off or more | 1 of 435 (0%) | 0 of 29 |
| average dot 6 pixels off or more | 1 of 435 (0%) | 0 of 29 |

## Where the lasers sit

Height above the point the scan is measured from, found from the scan itself (`cdm lasers`).

|  | scans | upper 32 lasers | lower 32 lasers | worst fit to a cone |
|---|---|---|---|---|
| KITTI | 27 | 20.3 cm | 12.1 cm | 3.0 mm |
| CARLA | 5 | 0.0 cm | 0.0 cm | 0.1 mm |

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
| clear noon, nothing wrong | all six fixes | 0 of 5 | 1 of 220 (0%) | no knock to find |
| camera turned by 0.5° half-way | before | 3 of 5 | 24 of 100 (24%) | 2 of 5, after 246 m (56 to 436) |
| camera turned by 0.5° half-way | four fixes | 1 of 5 | 3 of 100 (3%) | 4 of 5, after 116 m (96 to 116) |
| camera turned by 0.5° half-way | all six fixes | 0 of 5 | 1 of 100 (1%) | 5 of 5, after 116 m (96 to 116) |
| camera turned by 1° half-way | before | 3 of 5 | 24 of 100 (24%) | 2 of 5, after 66 m (56 to 76) |
| camera turned by 1° half-way | four fixes | 0 of 5 | 2 of 100 (2%) | 5 of 5, after 116 m (36 to 116) |
| camera turned by 1° half-way | all six fixes | 0 of 5 | 1 of 100 (1%) | 5 of 5, after 96 m (36 to 96) |
| night, nothing wrong | before | 3 of 5 | 17 of 220 (8%) | no knock to find |
| night, nothing wrong | four fixes | 1 of 5 | 3 of 220 (1%) | no knock to find |
| night, nothing wrong | all six fixes | 1 of 5 | 3 of 220 (1%) | no knock to find |
| heavy rain, nothing wrong | before | 1 of 5 | 11 of 220 (5%) | no knock to find |
| heavy rain, nothing wrong | four fixes | 1 of 5 | 2 of 220 (1%) | no knock to find |
| heavy rain, nothing wrong | all six fixes | 1 of 5 | 8 of 220 (4%) | no knock to find |
