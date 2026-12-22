# The third blind test, planned before any of its drives was downloaded

**The question.** How often does the monitor raise a false alarm, and does it still notice a real knock? The first two tests are 13 minutes of driving together. In the second, the final version raised two false alarms in four minutes at work, which fits any true rate between 0.6 and 17 in ten minutes.

**The roads.** Every KITTI drive that is left with more than 500 frames: 19 drives, 52 minutes. They are listed in [blind_drives_3.txt](blind_drives_3.txt), picked by [pick_kitti_drives.py](pick_kitti_drives.py).

**The versions.** The first monitor and the settings tagged `frozen-1` and `frozen-2`, unchanged. A newer version may join only if it was tuned on roads seen before and is tagged before the monitor runs on any drive of the list.

**What is counted**

1. False alarms in ten minutes at work. Each drive runs from start to end. Every time the light goes on counts as one, and every check stands for a second and a half. A parked car makes no checks, so it adds no time.
2. Healthy checks that read as knocked.
3. Checks that notice an error of 0.5°, 0.75°, 1° and 3°, and that correct 1° to within 0.3°.
4. Knocks of 0.5° and 1°, one in the middle of every full minute of driving: how many set off the alarm, and after how long.

**How sure it is.** Every number comes with a 95% range, found by drawing whole drives at random, again and again. Not checks: neighbouring ones share most of their scenes, so they are not separate pieces of evidence.

**Afterwards.** The raw results are committed before anyone reads them, and reported whatever they say. After that these drives count as seen.
