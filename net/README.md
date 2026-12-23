# The network

A camera and a lidar look at the same street. This network says how far the camera has been turned since the two were last lined up, and how sure it is of that. The car then adds up 25 answers and decides whether to switch on a warning light.

<!-- begin facts -->
1.1 million weights, 80 minutes of practice on a laptop's graphics chip, 7,267 photos, and nobody labelled one of them. In the car it is a file of 1.2 MB. On two threads of the laptop's processor one photo takes 50 ms, and the next one comes after 100.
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

## What I asked afterwards

One question at a time, and always the cheapest run that could say no. Where I could, I wrote down what I expected and committed it before the results. It stays, even where I was wrong. [The whole story of each](questions.md)

<!-- begin asked -->
| I asked | Written down before the runs | What came out |
|---|---|---|
| [Why does it see too little of a small turn?](questions.md#why-is-it-so-timid) | Because of the turns it practised with. With even ones it would see 100% of a tilt. | **I was wrong.** Where it's unsure it still sees only 80%. Its patches listen to their neighbours, which flattens a tilt, and hard practice adds to it. |
| [More practice, or easier practice?](questions.md#more-practice-or-easier-practice) | If hard examples bring at most 30% of the gain, it's the easier ones. From 70% it's simply more practice. | **Both.** They bring 37%. |
| [Does that help the light?](questions.md#ten-roads-or-one) | Nothing. I looked afterwards. | **Yes**, in three networks, on all 10 roads. My first measure had missed it: one road decided it. |
| [Why does every network lean on that one road?](questions.md#why-that-one-road) | If it's a false speed from the GPS unit, the lean falls below 0.1° without it, and nothing else changes much. | **The data was wrong, not the networks.** The tested one read 0.28° there before, and 0.03° now. The GPS unit had the car falling at 6 m/s. |
| [Would more roads help?](questions.md#would-more-roads-help) | With 14 roads instead of 27 it would be off by 0.39°, with 7 by 0.52°. | **I was wrong.** It's 0.31° and 0.34°. More streets of the same kind change little. |
| [Would a sharper photo help?](questions.md#would-a-sharper-photo-help) | Only if half the detail makes it at least 25% worse. | **No.** It's 3% worse. That saved me a rebuild and a night. |
| [Does a loss with more patience help?](questions.md#a-trick-that-didnt-help) | Nothing. | **No.** It's off by 0.33° and 0.35° with it, and by 0.30° and 0.33° without. |
| [Is a part of the error KITTI's?](questions.md#is-a-part-of-the-error-kittis) | Then rules and network lean the same way again, on 8 new roads of the same day. | **Probably.** The network did on 7, the rules on all 8. |
<!-- end asked -->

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

## Into the car

There is no Python in the car. The network goes into an ONNX file, its numbers shrink from 32 bits to 8, and the [C++ monitor](../monitor/src/network.cpp) does the rest: reading the photo, drawing the dots, adding up the votes. [same.py](same.py) then runs a whole drive through both and compares every answer.

<!-- begin car -->
|  | 32 bits | 8 bits |
|---|---|---|
| Size | 4.5 MB | 1.2 MB |
| The network for one photo, typical | 43 ms | 34 ms |
| The slowest in a hundred | 54 ms | 38 ms |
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

<!-- begin again -->
The tested file still had all 8 bits, so I let the new one drive the 19 blind roads as well. A check reads 0.007° differently, 0.05° at most, and of the half-degree turns that matter it notices 87% instead of 86%. But it raises 3 false alarms instead of 2. On one road 2 checks went from 4.98 and 4.96 pixels to 5.04 and 5.05, just over the bar of 5, and the network in 32 bits reads 4.97 and 4.99. So the 3 is as true as the 2: next to a limit a hair decides, and that's what the ranges are for.<!-- end again -->

### Mud on the lens

If mud covers the lens, the network says "not turned, give or take a lot". That must not pass for "all is well". So when an answer could be 5 pixels off by its own account, the check counts as unsure and leaves the light as it was.

## What it can't do

- **It knows one kind of car.** One camera, one lidar, dry roads around Karlsruhe by day. No night, rain or snow.
- **It reads too little of a tilt**: <!-- begin tilt -->92% of it<!-- end tilt -->.
- **It only looks for turning.** A camera that slid a few centimetres to the side is not in its practice.

## What I'd do next

KITTI has no road left that I haven't looked at. So another car comes first, because without new roads none of the other ideas can be tested.

- **Another car first.** Everything here is one car in one city by day. The next blind test has to be on [nuScenes](https://www.nuscenes.org/) or [Argoverse 2](https://www.argoverse.org/av2.html), with rain, night, and other lidars.
- **Practise where it does badly.** More streets like the ones it knows change nothing, [but others do](questions.md#would-more-roads-help).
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
