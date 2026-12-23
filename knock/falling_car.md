# The car that fell

Written on 22 December, after the third blind test. The first half was committed before the runs, the second half after them.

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
