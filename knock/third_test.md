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

## Changed on 22 December, before the first run

The plan above stands as it was committed. Since then two weak spots turned up, on roads seen before, and a second kind of monitor was built. No monitor has run on any of the 19 drives, and nobody has looked at their photos.

1. **Versions.** Four take part:

   | | |
   |---|---|
   | before | the first monitor |
   | all six fixes | tag `frozen-2` |
   | repaired rules | the same with `--look-further always --measure dots`, tag `frozen-3` |
   | network | a neural network trained on the 27 drives of the first round, tag `frozen-3` |

   `frozen-1` is left out. It lies between two of the others and would cost an hour of computing.
2. **What the limit is held against.** The repaired rules and the network count a check as bad when the average dot is 5 pixels off or more, which is 0.4° in the middle of the photo. The two older versions keep counting degrees, as they were frozen. One degree of tilt moves the average dot by 6.5 pixels, one degree sideways by 16.
3. **More errors.** Random directions had hidden that the six fixes can miss a camera turned straight sideways. So each window also gets exactly 2° to the left, right, up, down, and tilted.
4. **Windows that share nothing.** The errors are added to windows that have no scene in common, so each one is a separate piece of evidence.
5. **The range.** Every number gets the wider one of two ranges: drawing whole drives, as planned, and the exact range for that few separate tries. Drawing alone says "0 to 0" when no drive has a false alarm, and that would be too good to be true.
6. **The alarm.** It goes on after two bad checks in a row, as before. That is the result. What three, four and six would have done is listed as well, for information only.

7. **How sure the network is.** With every photo it also says how far off it may be. On the ten drives of the second round, which it never practised on, one number was set so that this is true: of 100 answers, 68 lie inside the give or take and 95 inside twice as much. On the new drives, with nothing wrong, we count again. This is extra: a camera that KITTI itself measured a little wrongly counts against it too.
8. **A dead camera.** Shown black photos on a known drive, the rules said that all was well. A photo without a single edge was left out of the count instead of counting as one that doesn't fit. That is repaired, with a test (`ADeadCameraIsNotAHealthyOne`), and all versions run with the new program. On real photos nothing changes: on three known drives, all three versions of the rules write the same file as before, to the last digit.
9. **Half a degree is not always the same.** If most of it is tilt, it moves the average dot by only 3 pixels. That is below the new limit, so the two new versions are right to stay quiet. In the rehearsal this was the case for 6 of 40 turns. So the 0.5° errors are counted a second time, with only those that move the average dot 5 pixels or more.

**The two questions to answer.** Do the repaired rules raise fewer false alarms than the first monitor? And is the network better than the repaired rules: fewer false alarms, and more of the 0.5° errors noticed? Whichever way it comes out, it goes on the front page.

**What it cannot show.** The car is on watch for 50 minutes at most. If a version raises no false alarm at all, its true rate can still be as high as 0.7 in ten minutes, or 4 in an hour. Showing one an hour takes about four hours without a false alarm.

## Added on 22 December, while the test was running

Nobody had opened a result by then. Nothing here changes a version or a run, only how the results are counted and compared.

10. **How the two questions get answered.** All versions drive the same roads, so they are compared road by road. The range of a difference comes from drawing whole roads again and again. That alone is too bold when only a few roads differ, so there is a second hurdle: let a coin decide on every road which of the two versions gets which result. If the difference then comes out at least as large in 1 of 20 cases or more, it may be luck, and the answer is "these roads can't tell". The sentences for every outcome are already written, in `verdict()` in [tools/summarise.py](../tools/summarise.py).

    An earlier draft of this rule tossed a coin for every alarm. Someone who reviewed it without seeing any result pointed out that a bad road gives several alarms at once, so they are not separate pieces of evidence. On made-up tests without any difference, that draft saw one too often.
11. **How sure a whole check is.** Item 7 is about single photos. A check adds up 25 of them, and its margin is only true if every photo makes its own mistakes. They don't: on the ten known drives, neighbouring photos share their mistakes, and 25 of them are worth about three. The margin of a check has to be 3.42 times as wide, by the same rule as in item 7. On the new drives we count how many checks lie inside it, as it is and 3.42 times as wide.
12. **Do the rules and the network lean the same way?** With nothing wrong, both read every one of the nine known drives of 26 September as turned a little to the right, by 0.07° and 0.05° on average. The one drive of 29 September they do not. KITTI measured its sensors once for each day, so that day's measurement is the likely reason, and neither of the two monitors. If that is so, both should lean to the right again on the eight new drives of that day. It also means that the 3.42 of item 11 may not fit the eleven drives of other days.
13. **Are the roads really new?** A drive that nobody has seen can still go down a street that somebody has. By GPS, 18 of the 19 drives never come within 20 metres of any street seen before, by the network or by us. One does for 1% of its photos. Counted by [overlap.py](overlap.py), drive by drive in [overlap.csv](../results/overlap.csv).
14. **Knocks in the middle of a minute.** Such a minute counts only if the light is still off when the knock comes. So the totals differ from version to version, and we list how many minutes were lit already. Some knocks of 0.5° hardly move the dots, as in item 9.

## How it came out

All 656 runs were done on 22 December at 15:27. The raw results were committed at once, and read after that. The [engineering notes](../ENGINEERING.md#does-it-work-on-real-roads) explain the results, and [results/README.md](../results/README.md) lists every number. Here is what the plan asked:

<!-- begin kept -->
| Written down before | What came out |
|---|---|
| Do the repaired rules raise fewer false alarms than the first monitor? | Yes: 2 against 31. |
| Is the network better than the repaired rules? | No. 2 false alarms against 2, and it notices 86% of the half-degree turns that matter, the rules 94%. |
| Item 7: of 100 single photos, 68 lie inside the network's give or take | Sideways 68 and tilt 68, so yes. Up or down only 57. |
| Item 11: a whole check needs a margin 3.42 times as wide | Yes. Then 71 of 100 lie inside, and 95 inside twice as much. Without it, 26. |
| Item 12: both lean to the right on the eight drives of 26 September | They did: the rules on 8 of them, the network on 7. On the 11 other drives it was 8 and 2. |
<!-- end kept -->

From here on the 19 drives count as seen. What I found when I looked for the reasons is in [net/README.md](../net/README.md#why-the-rules-won). It was not planned, so it needs a new test.

The sentence for "both raised the same number" had been missing. The prepared one would have said "0.0 fewer, and luck alone does that in 100 of 100 cases", so I added one that says it plainly.
