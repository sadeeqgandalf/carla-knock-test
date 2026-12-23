# The car that fell

Written on 22 December, after the third blind test. Everything up to "What came out" was committed before the runs, and the rest after them.

## What I saw

One of my ten check roads, 2011_09_26 0093, sets the bar for the light almost alone: [ten roads, or one?](../net/questions.md#ten-roads-or-one) With nothing wrong, every network reads it as tilted by about 0.3°. I had blamed the networks. Then I looked up what the rules read there, and it was 0.36° in the same direction, fading out at the same place. The rules have never learned anything, so they can't share a bad habit of a network.

Three guesses were wrong, and each took a minute to check:

- **The lidar isn't where KITTI says.** I moved it by 3 cm in every direction. That changes the tilt on this road by 0.02° at most.
- **The car nods while the laser turns.** The nod doesn't go with the tilt (0.07).
- **The lens is bent at the edges.** Then the same patches would miss in the same way on every road. They don't (0.03 to 0.10).

Then I looked at every number that I feed into the sweep correction. The laser sees the left a moment before the photo and the right a moment after, so I move its points by the car's own speed: ahead, to the side, and up. KITTI's GPS unit says that on this road the car moved **down**, at 6 metres per second for most of the drive, and lost 150 metres of height in 43 seconds. It's a street in an old town.

In narrow streets a GPS unit sees few satellites, and height suffers most. The unit even says so. It calls its own position there good to 30 metres, and on nearly all other drives to less than one. I had never read that column.

A false speed upwards pushes the points on one side up and on the other side down. That looks like a tilt, to the rules and to the network alike.

## The repair

A car doesn't fly. It goes where its nose points, so in its own frame the speed upwards is zero, on a hill as well. (KITTI's number is measured from the earth, not from the car. So on hills it was a little wrong even where the GPS was good.) The sweep correction now uses only the speed ahead and to the side. So does the rule that a scene counts once the car has moved.

## What must come out

Written down before the runs. If the false speed is the cause:

1. On 0093, the average tilt that the three networks and the repaired rules read with nothing wrong gets closer to zero than 0.1°. Before: about −0.3° and −0.36°.
2. On the other nine check roads it moves by less than 0.03°.
3. In the third blind test, the version with six fixes raised one of its two false alarms on 2011_09_30 0028, between photos 845 and 962. There the unit claims up to 7 metres per second upwards. This false alarm disappears.
4. The false alarms of the repaired rules and of the network in that test stay as they are. None of them lies in such a stretch.

All of these roads have been seen before. So this can show what the cause was, and not how good the light is on new roads.

## What came out

<!-- begin fell -->
**All four held.**

1. The lean on 0093 is gone.

| Tilt that it reads on 0093, nothing wrong | before | after |
|---|---|---|
| repaired rules | −0.36° | +0.02° |
| network in the blind test | −0.28° | +0.03° |
| second network | −0.33° | −0.05° |
| third network | −0.31° | −0.03° |

2. On the other nine check roads no reading moves by more than 0.013°.
3. The false alarm on 0028 is gone.
4. The rules still raise 2 false alarms in the third test and the network 2, on the same roads as before.

![Left: by the GPS unit the car falls by 176 metres, by its own nose the street is almost level. Right: the tilt that rules and network read along the drive, before and after the repair](../docs/falling.svg)

**And one that I hadn't predicted.** In the [second blind test](../results/README.md#second-blind-test-ten-kitti-drives) the version with six fixes still raised two false alarms. One of them was on 0093, and it's gone as well. So of its 4 false alarms in the two tests, 2 came from this one number.

**I had let it in myself.** My first version doesn't correct the sweep at all, and on this road it reads +0.05°, without a single bad check. The correction was right, and it does more good than harm. But with it the program began to believe a new number, and I never asked how good that number is.

## Could I have known?

**The unit isn't always right about itself.** On 0093 it calls its speed good to 0.5 m/s, typically, and there it's 6 off. On 0028 it says 0.2 at most where it's up to 7 off. So its own margin would have caught only one of the two.

**Its own gyros know better.** They measure where the nose points, and a car goes there. On 301 of the 433 photos of 0093 the speed upwards is more than 1 m/s away from that, and on 428 of the 5,177 of 0028. [prepare.py](../net/prepare.py) now checks this before it makes a single training example, and names the drives where it doesn't fit.

**The laser knows the speed as well.** Walls stand still. So I laid each scan on one from half a second before and looked how far the walls had moved ([gps.py](gps.py)). On a typical drive the laser and the GPS unit agree to 0.06 m/s. On 0093 they're 2.0 apart, and for a few seconds the unit has the car going backwards at 11 m/s, while it was driving ahead at 4. So its speed ahead is wrong there too, and the repair leaves that as it is. It does little harm: at that place the networks are off by less than a pixel. But a better light would get its speed from the wheels, or from the laser itself.
<!-- end fell -->

**What else hangs on this unit?** My check that the test roads were new: it goes by GPS as well ([overlap.py](overlap.py)). On 0093 the position can be 44 metres off. But the nearest road of the third test is some 700 metres away, so that check still holds.

## What I take from it

- **When a model is wrong the same way every time, look at the data before you change the model.** I had trained more than ten networks before I read this column.
- **Ask somebody who doesn't share its weakness.** The rules and the network work in completely different ways. When both are wrong in the same way, the first place to look is what they share: the input and the label.
- **A number that says how sure it is can be too sure.** I had checked that promise for my own network, and never for the GPS unit.
