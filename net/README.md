# The network

A camera and a lidar look at the same street. This network says how far the camera has been turned since the two were last lined up, and how sure it is of that. The car then adds up 25 answers and decides whether to switch on a warning light.

<!-- begin facts -->
1.1 million weights, 80 minutes of practice on a laptop's graphics chip, 7,267 photos, and nobody labelled one of them. In the car it is a file of 1.2 MB. On two threads of the laptop's processor one photo takes 51 ms, and the next one comes after 100.
<!-- end facts -->

![One photo on its way through the network](../docs/network.jpg)

*Top: the camera got turned by 2°, so the laser's dots hang beside the two cyclists. The network says how far it turned, and the dots can be put back. Middle: the two eyes give matching things matching colours, a little further right in the dots' picture. Bottom: whose vote counts. The brighter, the more, and mostly the middle of the street. The network had never practised on this road.*

## Labels for free

The camera was fine on all of these roads. So I turn the photo by a random angle and leave the dots where they are, which is just what a knock does. The angle is the label. [pairs.py](pairs.py)

## Four steps, and only three are learned

1. **Look.** One small residual network turns the photo into features, another one the dots.
2. **Compare.** For every patch of dots: how well does it fit in 196 places around it? One dot product each.
3. **Vote.** Every patch first looks at its neighbours, across half of the photo, and then says how far its dots have to slide, and how sure it is.
4. **Add up.** One turn has to explain all 784 votes, and sure votes count more. This is weighted least squares, not learning. The network never has to learn what a rotation is, or how this one car was put together.

[model.py](model.py)

## The loss: wrong costs a lot, unsure costs a little

Each vote is a bell curve with a middle and a width, and pays −log probability of the truth: `error² / 2σ² + log σ`. For a given error the cheapest width is the size of that error, so it pays to be honest.

Three more losses help:

- **The two eyes have to agree.** Cross-entropy over the 196 places: which one fits?
- **The answer has to be right too**, not only the votes. The same −log probability, for the sum of all votes.
- **It has to learn to say "no idea".** In every batch, two examples get the photo of another road. Nobody can know the turn there, so the cheapest answer is "0°, give or take 10°".

[loss.py](loss.py), and what each of them wants, as [tests](../tests/test_net.py)

### A trick that didn't help

With this loss, a patch that starts out wrong can learn to say "no idea", and then its error hardly pulls any more. Against that, [Seitzer et al., 2022](https://arxiv.org/abs/2203.09168) weigh each vote by its own σ. The reason sounded right, so I built it in. Later I checked: the same practice with it and without it, from two random starts each.

![How far off on new roads during practice, with the trick and without it](../docs/losses.svg)

<!-- begin ablation -->
| How far off on new roads, after 16,000 steps | first random start | second random start |
|---|---|---|
| the loss as it is in the book | 0.30° | 0.33° |
| each vote weighted by its σ | 0.33° | 0.35° |
<!-- end ablation -->

Both runs without the trick came out ahead, but not by much. If it changed nothing at all, luck alone would give that order in 1 of 6 cases, so this doesn't prove that it hurts. But a trick has to earn its place, and this one hasn't. The network in the blind test still has it inside, because it was frozen before I knew. The next one won't.

## The first one cheated

It did well in every test I had. Then I showed it a black photo, and it still read almost half of every turn up or down.

![What two networks read off a black photo](../docs/cheat.svg)

I had turned the dots in practice instead of the photo. The label is the same either way. But a lidar's rings are level on every road, and now they turned along, so the network could read a part of the answer off the rings alone.

With a clean lens it still worked, which is why no test had caught it. But in a real car the rings always look level. So with mud on the lens it said "all is well", and was sure of it. A warning light must never do that.

<!-- begin cheat -->
| What it gets to see | What was turned | 1. the dots turned | 2. the photo turned | 3. and practice like the job |
|---|---|---|---|---|
| Everything | the photo, as in a car | 0.2° off, says ±0.2° | 0.3° off, says ±0.4° | 0.3° off, says ±0.3° |
| A black photo | the dots | 1.6° off, says ±2.5° | 2.5° off, says ±22° | 2.5° off, says ±28° |
| The photo of another road | the dots | 2.6° off, says ±1.0° | 2.4° off, says ±22° | 2.3° off, says ±28° |
| The photo of another road | that photo | 2.8° off, says ±1.1° | 2.4° off, says ±22° | 2.3° off, says ±28° |
| No dots | the photo | 5.3° off, says ±1.2° | 2.5° off, says ±22° | 2.5° off, says ±27° |
| Nothing, and says 0° every time |  | 2.2° off | 2.2° off | 2.2° off |
<!-- end cheat -->

With a black photo, the first network knew a part of what nobody can know. Worse, it was sure of itself where it was lost: look at the row without dots. The other two are lost as well, but they say so. The second was a little less accurate than the first. I kept it all the same, and trained it further. [cheat.py](cheat.py)

The test has to be fair, too. My first version turned the photo of the new networks and then made it black. The turn wasn't in that picture any more, so even the first network would have passed. Now all of them get the same traps.

## The exam

Ten whole roads it never practised on, the same checks as the hand-made rules get. "Knocked" means that the average dot is 5 pixels off or more. Neighbouring checks share photos, so the <!-- begin checks -->174 checks in each row are worth 40 separate ones<!-- end checks -->.

<!-- begin exam -->
| Checks that say “knocked” | 1. the dots turned | 2. the photo turned | 3. and practice like the job |
|---|---|---|---|
| Nothing is wrong | 0 of 174 (0%) | 0 of 174 (0%) | 0 of 174 (0%) |
| Turned 0.5° to the left | 174 of 174 (100%) | 166 of 174 (95%) | 171 of 174 (98%) |
| Turned 0.5° to the right | 174 of 174 (100%) | 174 of 174 (100%) | 174 of 174 (100%) |
| Turned 0.5° up | 174 of 174 (100%) | 174 of 174 (100%) | 174 of 174 (100%) |
| Turned 0.5° down | 174 of 174 (100%) | 166 of 174 (95%) | 168 of 174 (97%) |
| Turned 1° to the left | 174 of 174 (100%) | 174 of 174 (100%) | 174 of 174 (100%) |
| Turned 1° to the right | 174 of 174 (100%) | 174 of 174 (100%) | 174 of 174 (100%) |
| Tilted by 1° | 141 of 174 (81%) | 126 of 174 (72%) | 140 of 174 (80%) |
| Turned 2° to the left | 174 of 174 (100%) | 174 of 174 (100%) | 174 of 174 (100%) |
| Turned 2° to the right | 174 of 174 (100%) | 174 of 174 (100%) | 174 of 174 (100%) |
| Turned 2° up | 174 of 174 (100%) | 174 of 174 (100%) | 174 of 174 (100%) |
| Turned 2° down | 174 of 174 (100%) | 174 of 174 (100%) | 174 of 174 (100%) |
| Tilted by 2° | 174 of 174 (100%) | 174 of 174 (100%) | 174 of 174 (100%) |
<!-- end exam -->

I chose between the networks on these ten roads, so they can't be the final word. That is the [third blind test](../knock/third_test.md), on 19 roads that neither the network nor I had seen. [check.py](check.py)

<!-- begin blind -->
There it raised 2 false alarms in 47 minutes on watch. It noticed 243 of 281 turns of half a degree that move the average dot by 5 pixels or more. How that compares with the rules: [front page](../README.md#does-it-work-on-real-roads).
<!-- end blind -->

## Why the rules won

I had hoped for another answer, so I looked for the reason. None of this was planned before the test.

<!-- begin moved -->
**It reads a small turn a little too small.** Of half a degree it sees 97% when the camera turns up or down, 92% when it turns sideways, and 93% of a tilt. So a turn just over the bar comes out just under it. The rules noticed 27 turns that the network missed, and it read 20 of those as 4 to 5 pixels.

**Lowering the bar doesn't rescue it.** At 4.5 pixels it notices 93%, almost as many as the rules, but then it raises 4 false alarms instead of 2.

![False alarms against turns noticed, with the bar at seven heights](../docs/bar.svg)

<details>
<summary>The same as a table</summary>

| The bar | repaired rules | network | both have to say so |
|---|---|---|---|
| 3 pixels | 5 false alarms, notices 100% | 20 false alarms, notices 99% | 2 false alarms, notices 99% |
| 3.5 pixels | 3 false alarms, notices 100% | 12 false alarms, notices 98% | 1 false alarm, notices 98% |
| 4 pixels | 2 false alarms, notices 100% | 9 false alarms, notices 96% | 1 false alarm, notices 96% |
| 4.5 pixels | 2 false alarms, notices 98% | 4 false alarms, notices 93% | 0 false alarms, notices 92% |
| **5 pixels**, as tested | 2 false alarms, notices 94% | 2 false alarms, notices 86% | 0 false alarms, notices 85% |
| 5.5 pixels | 2 false alarms, notices 84% | 1 false alarm, notices 75% | 0 false alarms, notices 68% |
| 6 pixels | 2 false alarms, notices 71% | 1 false alarm, notices 60% | 0 false alarms, notices 52% |

</details>

**They never fail at the same moment.** Of 1,877 checks with nothing wrong, the rules got 12 wrong and the network 10, and not one was the same check. Each is weak where the other is strong:

![Two places where the network raised a false alarm, and two where the rules did](../docs/failures.jpg)

On the motorway everything runs along the road, so nothing tells the rules that the camera has turned sideways. The network got every check there right. Between hedges in glaring sun it was the other way round. If the light needed both of them, it would have stayed off on all 19 roads, and with the bar at 4.5 pixels it would still notice 92%. But I saw that after reading the results. So it's an idea for the next test, not a result of this one, and none against 2 is too few to tell apart anyway.
<!-- end moved -->

### Why is it so timid?

For one photo, many turns are possible, and the loss is lowest at their average (UDL 5.3, page 61). In practice a third of all turns were small on purpose, and some were zero. So where the photo leaves a doubt, that average lies closer to zero than the truth. If that is the reason, the network must see less of a turn where it is less sure. It does. [timid.py](timid.py)

![How much of a tilt the network sees, by how sure it is, beside what a perfect learner would see](../docs/timid.svg)

<!-- begin timid -->
The line isn't fitted. It's calculated from the loss and from the turns that the network practised with. The dots are the network itself, on 1,092 photos of ten roads it never practised on, sorted by how sure it is. A perfect learner would see 97% of a tilt where the photo is clear and 87% where it isn't. Mine sees 95% and 84%. So most of this isn't a mistake of the network. It does what I asked for, and I asked for the wrong thing. Not all of it fits, though: of a tilt by a quarter of a degree a perfect learner would see only 78%, and mine sees 90%.

**The test for this explanation**, written down before the training: practise again with turns spread evenly, without the extra helping of small ones. Then a perfect learner would see 100% of a tilt, however unsure it is. If my network still sees much less where it's unsure, the explanation is wrong.

**The explanation was wrong.** Two trainings with even turns, compared with two of the same length as before: where the network is least sure, it now sees 80% of a tilt instead of 73%. By the book it should have been 100%. So something else makes it timid, and I don't know yet what.

It has the price that the book names (UDL 8.3.3, page 125). With nothing wrong, one photo misses the tilt by 0.38° instead of 0.29°. Does the light gain by it? It needs room for its bar, between healthy checks and those with a turn of half a degree that matters. With even turns, 19 of 20 healthy checks read under 3.6 pixels, and 19 of 20 of the others over 4.6, 1.29 times as much. Before, it was 3.0 and 4.2, 1.39 times as much. So even turns alone make it worse, and I'd leave the practice as it is.
<!-- end timid -->

<!-- begin listening -->### Then what is it?

I looked for this after the result. So it's an explanation that fits, not one that has passed a test.

**Only the tilt is left.** Sideways, even turns did what the book says: of a turn by a quarter of a degree the two networks now see 99% and 96%, and before it was 87% and 88%. Of one degree up, down or sideways they see 97 to 100%, however unsure they are. Only a tilt still shrinks with doubt. What is special about it? It slides the dots up on one side of the photo and down on the other, and most of all at the edges.

**The patches listen to each other.** At the edge, a tilt by 1° slides the dots by half a degree, and so does a turn up by 0.5°. A patch that only looks at itself would have to say the same both times. But the networks see 100% and 96% of the turn up, and only 88% and 84% of the tilt. So it's the neighbours that make the difference: towards the middle, a tilt gets smaller.

**How far do they listen?** I drew dots that no camera can see: in the left half those of a camera that looks a degree too high, in the right half those of one that looks a degree too low. A patch that decides for itself would jump from one to the other. Mine slide, over some 22 patches.

![Left: the dots jump in the middle, what the patches say slides. Right: a turn up is seen in full everywhere, a tilt is not at the edges, and the slope on the left predicts how much is missing](../docs/listening.svg)

The slope says how much a patch listens to a neighbour at each distance. Through the filters it could hear one 23 patches away, but three quarters of what it listens to lies within 8. (Researchers call that the effective receptive field: [Luo et al., 2016](https://arxiv.org/abs/1701.04128).)

From this curve alone, with nothing fitted, I can calculate what becomes of a tilt: 88% and 87% is left at the edges, and 94% over the whole photo. Where the networks are surest, they see 94% and 91%. So on clear photos that's nearly all of it.

**It doesn't explain the doubt.** Where they are least sure, they see 83% and 77%. [copying.py](copying.py)
<!-- end listening -->

### More practice, or easier practice?

First I blamed the filters for that. Through a keyhole at the edge, a tilt looks like a turn up, so a patch that sees only a part of the photo can't tell the two apart. <!-- begin rounds -->But the tested network has the same filters, and it stays only 2 points below the book's line, on average over all photos. Before its second round of practice it stayed 6 points below. So it's not what a patch gets to see, it's how the network has practised.

That round also did more for the light than anything else I tried with the network, and I hadn't noticed: the small turns that matter read 1.64 times as much as the healthy checks, and before it was 1.35 times. But it changed two things at once. It was more practice, and its examples were like the job: no dots missing or moved, nothing out of focus, and the view turned a little less.

The book has a reason to blame the examples. Noise in the input flattens what a network learns (UDL 9.3.4, page 149, and on paper in problem 9.3, page 160). For a straight line it's the same as weight decay (D2L 5.6, page 195). Flattened means that the answer moves less than the turn did, and that's just what timid is.

**The test:** two networks get a second round twice, from the same weights and with as many steps. Once with examples like the job, once with hard ones as in the first round. **The rule, written down before the training:** the gain is how much closer a network gets to the book's line. If the hard examples bring at most 30% of it, it's the examples that count. If they bring at least 70%, it's simply more practice. In between it's both.

|  | below the book's line | room for the bar | one photo is off by |
|---|---|---|---|
| before the second round | 7.9 and 6.5 points | 1.35 and 1.43 | 0.30° and 0.33° |
| second round, hard examples | 6.5 and 5.9 points | 1.34 and 1.37 | 0.27° and 0.30° |
| second round, examples like the job | 4.7 and 4.4 points | 1.40 and 1.39 | 0.26° and 0.27° |

Two numbers each, for the two networks.

**It's both.** The hard examples brought 37% of the gain, so some of it was simply more practice, and some of it easier examples. For the light, the small turns that matter now read 1.40 and 1.39 times as much as the healthy checks after a round like the job, and 1.34 and 1.37 times after a hard one. So the next network gets its second round with examples like the job.
<!-- end rounds -->

## Would more roads help?

Recording a road costs a driver half a day, so it pays to know before sending somebody out. I reasoned like this: the error on new roads has two parts. One is left even on roads it has practised on, and that's 0.20°. The other comes from having seen too few roads, and its square should shrink with 1/roads.

That rule makes a prediction, and it can be checked without driving anywhere: practise on fewer roads. I committed the middle column of this table before the first of those runs was started.

<!-- begin worth -->
| Practised on | the rule says | first random start | second random start |
|---|---|---|---|
| 7 roads | 0.52° | 0.33° | 0.34° |
| 14 roads | 0.39° | 0.32° | 0.30° |
| 27 roads |  | 0.30° | 0.33° |
| 54 roads | 0.27° |  |  |
| 108 roads | 0.24° |  |  |

**The rule was wrong.** For 14 roads it said 0.39°, and the two runs came out at 0.32° and 0.30°. For 7 roads it said 0.52°, and it was 0.33° and 0.34°.

**Where I went wrong.** I had taken the error on known roads for the part that more roads can't remove. But a network learns its practice roads by heart, so that number is far too good. There are three sources of error (UDL 8.2, page 122), and I should have asked each of them:

- **Variance:** does it change from one training to the next? Hardly. Two networks with different random starts share 91% of their squared error in the tilt, and 85% sideways. So averaging several of them wouldn't help much either (UDL 9.3.2, page 146).
- **Noise:** is my label wrong? For the tilt, no. With nothing wrong, the networks read some roads as tilted from beginning to end, by up to 0.5°, and they agree with each other. The rules, which work in a completely different way, never read more than 0.08° on those roads.
- **Bias:** what every network gets wrong that is made and trained like this one. That's what is left.

What makes them lean I don't know yet. The road where they lean most has deep shade on one side, and a tilt can only be seen from both. So I lifted the shadows and asked again: 0.17° on average instead of 0.18°. It isn't the shade.

![Left: two networks miss the tilt of the same photos in the same way. Right: more practice roads help on the roads where the network does badly, and not on the others](../docs/blame.svg)

**More roads still help where it does badly.** The networks from 7 and from 14 roads have never seen 13 of the other practice roads either, so those became a second exam. There, twice the roads brought 0.46° down to 0.35°. Where the network already is at about 0.25°, more roads change nothing. Four of my ten check roads are like that, but only two of the other 13.

So I wouldn't send a driver out for more streets like these, but I would for those where the network still fails. And to get below 0.25°, the recipe has to change: the loss, the turns it practises with, the size of the photo. [unseen.py](unseen.py)
<!-- end worth -->

## Would a sharper photo help?

The network sees every photo at half its size. The rules see all of it. For the full size I'd have to rebuild a good part of this, and then practise for a night. So first the cheap question: what does it cost to take detail *away*? The same network practises again, but photo and dots are drawn at half the size once more and stretched back (`--coarse 2`).

People who train language models decide like that too: small runs first, a line through them, and only then the big one. On such a line, twice as much always helps by the same factor (D2L 11.9.4, page 470).

**The rule, written down before the training:** if half the detail makes it at least 25% worse, then twice the detail could make it 20% better, and that's worth a night. If not, the size of the photo isn't what holds it back.

<!-- begin detail -->With half the detail one photo is off by 0.33° and 0.32°, instead of 0.30° and 0.33°. That's 3% worse. Sideways it went from 0.081° to 0.088°, the tilt from 0.26° to 0.27°. By my rule that's too little. The size of the photo isn't what holds the network back, and I've saved myself a rebuild and a night.
<!-- end detail -->

## Is "give or take 0.1°" true?

A bell curve makes a promise: 68 of 100 true answers lie inside the give or take, and 95 inside twice as much. So I counted.

<!-- begin widths -->
| Of 100 true answers, so many lie | should be | roads it practised on | new roads | new roads, all widths × 1.35 |
|---|---|---|---|---|
| inside its give or take | 68 | 76 | 54 | 69 |
| inside twice as much | 95 | 97 | 87 | 95 |
<!-- end widths -->

On roads it had practised on, the network was a little too modest. On new ones it was too sure of itself, because there it makes larger mistakes and doesn't know. One number repairs that. It is found on roads the network never practised on, it stretches every give or take by the same factor, and it changes no answer. With the number found on nine of the ten roads and tried on the tenth, the result is the same. [widths.py](widths.py)

### Twenty-five photos are worth three

The car adds up 25 photos before it says anything. If every photo made its own mistakes, most of them would cancel out, and the sum would be five times as exact as one photo. That's what the network counts on. But neighbouring photos show almost the same street, so they make the same mistakes, and those stay.

<!-- begin together -->
On the ten new roads, 25 photos were worth as much as 2.7 that make their own mistakes.

| A whole check of 25 photos, nothing wrong | inside its give or take, should be 68% | inside twice as much, should be 95% |
|---|---|---|
| as the network says it | 23% (11 to 41) | 46% (30 to 65) |
| 3.42 times as wide | 67% (46 to 80) | 97% (80 to 100) |
<!-- end together -->

The answers stay as they are. What was wrong is how sure the sum is of itself, and one number repairs that too. I found it while the blind test was running, wrote it into the plan, and the new roads had to show whether it holds. It held, so the program in the car uses it since then. The tested one did not.

<!-- begin promise -->
On the 19 roads of the blind test, with nothing wrong, so many of 100 answers lay inside the give or take: up or down **57** (52 to 62), sideways **68** (63 to 72), tilt **68** (63 to 73). So for up or down it's still too sure of itself. Or KITTI's own calibration is a little off there. This count can't tell the two apart. 

A whole check, 3.42 times as wide as it says: **71** of 100 (66 to 76), and 26 as it is. So that number held too. In brackets: the 95% range.
<!-- end promise -->

What does it change? With mud on the lens, a lot: there the margin decides. With a clean one, hardly anything. <!-- begin clear -->On the 19 blind roads it would have changed 7 of 1,877 checks to "I can't tell", on 2 roads, and no light. One of the two is a road where the network also raised a false alarm. So it does know where it stands on thin ice.<!-- end clear -->

### Is a part of the error KITTI's?

<!-- begin lean -->
With nothing wrong, the network read 9 of 9 roads of 26 September as turned a little to the right, by 0.05° on average. The rules, which work in a completely different way, read all 9 of them so, by 0.07°. The one road of another day neither of them did. KITTI measured its sensors once for each day. If that day's measurement was a little off, then those two are right and my label is wrong. The blind test had 8 more roads of that day, and the plan said what they should show: both leaning to the right again. They did. The network read 7 of them to the right, by 0.04° on average, the rules all 8, by 0.07°. On the 11 roads of other days it was −0.01° and 0.02°. So a part of what I count as error is probably not theirs.
<!-- end lean -->

## Into the car

There is no Python in the car. The network goes into an ONNX file, its numbers shrink from 32 bits to 8, and the [C++ monitor](../monitor/src/network.cpp) does the rest: reading the photo, drawing the dots, adding up the votes. [same.py](same.py) then runs a whole drive through both and compares every answer.

<!-- begin car -->
|  | 32 bits | 8 bits |
|---|---|---|
| Size | 4.5 MB | 1.2 MB |
| The network for one photo, typical | 37 ms | 34 ms |
| The slowest in a hundred | 44 ms | 40 ms |
| Away from PyTorch's answer, typical (2011_09_26 0106, 59 photos) | 0.000° | 0.018° |
| Away from PyTorch's answer, typical (2011_09_29 0004, 104 photos) | 0.001° | 0.025° |
<!-- end car -->

### The same file, another answer

Then I tried the file on another processor. My laptop has special instructions for networks in 8 bits (VNNI). Many servers and older cars don't. They add two products in 16 bits, and with large weights such a sum can overflow. It is then cut off, and nothing reports it.

<!-- begin processors -->
| Away from PyTorch's answer, at most, in seven knocks | this laptop, with VNNI | AMD Zen 3, without | Intel Skylake server, without |
|---|---|---|---|
| weights in 8 bits | 0.03°, its give or take by 1% | **0.18°, its give or take by 58%** | **0.18°, its give or take by 58%** |
| weights in 7 bits | 0.03°, its give or take by 2% | 0.03°, its give or take by 2% | 0.03°, its give or take by 2% |
<!-- end processors -->

The cure is to use only 7 of the 8 bits of every weight. The processors without VNNI are emulated with QEMU, and [a test](../monitor/tests/test_same_answers.cpp) compares the answers with PyTorch's on every machine that builds the program. [processors.py](processors.py)

<!-- begin again -->The tested file still had all 8 bits, so I let the new one drive the 19 blind roads as well. A check reads 0.007° differently, 0.05° at most, and of the half-degree turns that matter it notices 87% instead of 86%. But it raises 3 false alarms instead of 2. On one road 2 checks went from 4.98 and 4.96 pixels to 5.04 and 5.05, just over the bar of 5, and the network in 32 bits reads 4.97 and 4.99. So the 3 is as true as the 2: next to a limit a hair decides, and that's what the ranges are for.<!-- end again -->

### Mud on the lens

If mud covers the lens, the network says "not turned, give or take a lot". That must not pass for "all is well". So when an answer could be 5 pixels off by its own account, the check counts as unsure and leaves the light as it was.

## What it can't do

- **It knows one kind of car.** One camera, one lidar, dry roads around Karlsruhe by day. No night, rain or snow.
- **It reads too little of a tilt**: <!-- begin tilt -->92% of it<!-- end tilt -->.
- **It only looks for turning.** A camera that slid a few centimetres to the side is not in its practice.

## What I'd do next

KITTI has no road left that I haven't looked at. So another car comes first, because without new roads none of the other ideas can be tested.

- **Another car first.** Everything here is one car in one city by day. The next blind test has to be on [nuScenes](https://www.nuscenes.org/) or [Argoverse 2](https://www.argoverse.org/av2.html), with rain, night, and other lidars.
- **Practise where it does badly.** More streets like the ones it knows change nothing, [but others do](#would-more-roads-help).
- **Both have to say so.** Rules and network never failed at the same check.
- **Wait a little longer.** A knock stays, and a false alarm passes. <!-- begin wait -->On the 19 blind roads, 9 bad checks in a row instead of 2 would have silenced every false alarm, of the rules and of the network. Of the 41 knocks by one degree that had the time for it, both would still have caught all of them, 10 seconds later.<!-- end wait -->
- **A camera that slid.** A turn moves all dots alike, a slide moves the near ones most. The votes could tell the two apart, but practice would need both.
- **The time on a car's own computer.** So far it's from a laptop.

## Do it again

A laptop is enough. I used an RTX 3050 with 4 GB of memory, where the 40 minutes of the two runs were <!-- begin steps -->16,686 and 8,533<!-- end steps --> steps. The clock ends a run, so a faster card gives more practice. With `--steps` instead of `--minutes` it is the same everywhere.

```bash
pip install -r net/requirements.txt
monitor/scripts/get_kitti_partial.py ~/datasets/kitti $(cat net/roads.txt)                # 37 drives, 29 GB on the disk
python net/prepare.py --data ~/datasets --out ~/datasets/knock_net                        # photos and dots, once
python net/train.py --roads ~/datasets/knock_net --out runs/second --minutes 40
python net/train.py --roads ~/datasets/knock_net --out runs/third --minutes 40 --start runs/second/net.pt --same --view 2 6 2 --batch 32 --rate 1e-3
python net/widths.py --roads ~/datasets/knock_net --net runs/third/net.pt --out runs/third/honest.pt
python net/check.py --roads ~/datasets/knock_net --net runs/third/honest.pt --out results/net/exam_third.csv
python net/cheat.py --roads ~/datasets/knock_net --net runs/third/honest.pt --out results/net/cheat_third.csv
python net/export.py pack --net runs/third/honest.pt --roads ~/datasets/knock_net --out deploy && python net/export.py shrink --out deploy
cmake -S monitor -B monitor/build -DCDM_NETWORK=ON && cmake --build monitor/build -j
monitor/build/cdm network --drive DRIVE --net deploy/net.int8.onnx --sweep cw --min-travel 1 --measure dots --out out.csv
```

## Read along

Written with two textbooks next to it: *Dive into Deep Learning* by Zhang, Lipton, Li and Smola (first edition, Cambridge) and *Understanding Deep Learning* by Prince. The comments in the code name the pages.

| The question | UDL | D2L | Here |
|---|---|---|---|
| How do I turn a question into a loss? | 5.1 to 5.3 | 3.1.3, 4.1.2 | [loss.py](loss.py) |
| Why does a network of filters suit pictures? | 10.1 to 10.3 | 7.1, 7.2 | [model.py](model.py), the eyes |
| How do two things get compared? | 12.2 | 11.3 | [model.py](model.py), `compare` |
| How does it learn? | 6.2, 6.4 | 3.6 | [train.py](train.py) |
| Has it learned enough, or too much? | 8.2, 9.3 | 3.6.2 | [train.py](train.py), the three runs |
| Does it know what it doesn't know? | 5.3, 9.3.5 | | [widths.py](widths.py) |
| Is it any good? | 8.5 | 4.6, 4.7 | [check.py](check.py), [cheat.py](cheat.py) |
| Why does it say a bit less than there is? | 5.3.2 | | [timid.py](timid.py) |
| Whom does a patch listen to? | 10.2.6 | 7.2.6 | [copying.py](copying.py) |
| Where does its error come from? | 8.2, 9.3.2 | | [unseen.py](unseen.py) |

## The weights

[knock.int8.onnx](knock.int8.onnx) learned from the [KITTI dataset](https://www.cvlibs.net/datasets/kitti/), © Karlsruhe Institute of Technology and Toyota Technological Institute at Chicago, [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/). So the weights are for non-commercial use only, under the same licence. The code is MIT.
