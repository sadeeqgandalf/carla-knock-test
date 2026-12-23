# What I asked the network afterwards

The [network](README.md) had passed its test, and I still didn't know why it does what it does. So I asked one question at a time, always with the cheapest run that could say no.

Where I could, I wrote down what I expected, and what would prove me wrong, and committed it before the training. Those lines stay as they were, even where I was wrong. "Off" always means: on ten whole roads that the network never practised on.

## Why is it so timid?

For one photo, many turns are possible, and the loss is lowest at their average (UDL 5.3, page 61). In practice a third of all turns were small on purpose, and some were zero. So where the photo leaves a doubt, that average lies closer to zero than the truth. If that is the reason, the network must see less of a turn where it is less sure. It does. [timid.py](timid.py)

![How much of a tilt the network sees, by how sure it is, beside what a perfect learner would see](../docs/timid.svg)

<!-- begin timid -->
The line isn't fitted. It's calculated from the loss and from the turns that the network practised with. The dots are the network itself, on 1,092 photos of ten roads it never practised on, sorted by how sure it is. A perfect learner would see 97% of a tilt where the photo is clear and 87% where it isn't. Mine sees 95% and 84%. So most of this isn't a mistake of the network. It does what I asked for, and I asked for the wrong thing. Not all of it fits, though: of a tilt by a quarter of a degree a perfect learner would see only 78%, and mine sees 90%.

**The test for this explanation**, written down before the training: practise again with turns spread evenly, without the extra helping of small ones. Then a perfect learner would see 100% of a tilt, however unsure it is. If my network still sees much less where it's unsure, the explanation is wrong.

**The explanation was wrong.** Two trainings with even turns, compared with two of the same length as before: where the network is least sure, it now sees 80% of a tilt instead of 73%. By the book it should have been 100%. So something else makes it timid, and I don't know yet what.

It has the price that the book names (UDL 8.3.3, page 125). With nothing wrong, one photo misses the tilt by 0.38° instead of 0.29°. Does the light gain by it? It needs room for its bar, between healthy checks and those with a turn of half a degree that matters. With even turns, 19 of 20 healthy checks read under 3.6 pixels, and 19 of 20 of the others over 4.6, 1.29 times as much. Before, it was 3.0 and 4.2, 1.39 times as much. So even turns alone make it worse, and I'd leave the practice as it is.
<!-- end timid -->

<!-- begin listening -->
### Then what is it?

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

<!-- begin one_road -->
### Ten roads, or one?

I looked at this after the result.

**The leap for the light didn't seem to come back.** The tested network had gone from 1.35 to 1.64 times. The same kind of round now went from 1.35 to 1.40 and from 1.43 to 1.39. So I asked where that number comes from.

![Healthy checks of the tested network, road by road. The highest ones are all on one road](../docs/one_road.svg)

**From one road.** The bar has to stand above 19 of 20 healthy checks, so the 9 highest of 174 decide. In all 8 networks, 8 or 9 of those 9 come from the same road. I thought I was measuring ten.

**Many checks, few roads.** The tested network noticed 88% of 1,914 turns of half a degree that matter. By the book that's good to ±1.4 points (D2L 4.6.1, page 149). But the formula wants examples that have nothing to do with each other (D2L 3.6.1, page 113), and two checks on one road have a lot in common. If I draw whole roads at random instead, it's 84% to 93%. So 1,914 checks tell me as much as some 210 separate ones would. In the blind test I had counted roads from the start. Here I forgot.

**Counted by roads, it did come back.** At the bar that the light really has, 5 pixels, a round like the job makes all three networks notice more, and on every one of the ten roads: 80% became 88%, 83% became 89%, 84% became 89%. After hard examples it's 84% and 86%, and that's behind on 10 and 9 of the ten. The network hasn't just become louder. No healthy camera raises a false alarm, and the highest healthy reading is 4.0 pixels, against 3.9 after hard examples.

So the next network practises hard first, and then like the job. The verdict on even turns used the same number, but it doesn't hang on that road: without it, they are even further behind, with 1.33 and 1.38 against 1.76 and 1.56. From now on, a number only counts here if it holds road by road.
<!-- end one_road -->

### Why that one road?

<!-- begin falling -->
I had blamed the networks. All of them read this road as tilted by about 0.3°. Then I looked up what the rules read there: 0.36°, in the same direction. The rules have never learned anything, so they can't share a bad habit with a network. All they share is what they are fed.

![Left: by the GPS unit the car falls by 176 metres, by its own nose the street is almost level. Right: the tilt that rules and network read along the drive, before and after the repair](../docs/falling.svg)

**KITTI's GPS unit says that the car is falling**, at 6 metres per second, in a street of an old town. The laser turns while the car drives, so I move its points by the car's speed. A false speed upwards lifts the points on one side and lowers them on the other, and that looks just like a tilt. So the networks had read their input correctly. The input was wrong.

**Written down before the runs:** without that number, the lean on this road falls below 0.1°, and on the other nine nothing moves by more than 0.03°. It's 0.05° at most now, and 0.01°. [The whole story](../knock/falling_car.md)

**None of my answers changes, but now I can see them better.** I asked the same ten networks again, with the right dots and without any new practice. Hard examples still bring 37% of the gain, and even turns are still worse for the light. But the 9 highest healthy readings come from three or four roads now, not from one. And a round like the job shows in my first measure as well, for all three networks: 1.56 became 2.01, 1.72 became 1.90, 1.63 became 1.79. One road with wrong data had drowned that out.

On average, repairing one column brought the ten networks 0.31 more room for the bar. A whole round of practice brings 0.26. That's for these ten roads: where the GPS works, the repair changes nothing. Even so, from now on I look at the data before I train.
<!-- end falling -->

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
- **Noise:** is my label wrong? For the tilt, no. With nothing wrong, the networks read some roads as tilted from beginning to end, by up to 0.5°, and they agree with each other. The rules, which work in a completely different way, never read more than 0.08° on those roads. (On one road the rules did agree with the networks. There the label was right too, but [the dots were wrong](#why-that-one-road).)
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

<!-- begin detail -->
With half the detail one photo is off by 0.33° and 0.32°, instead of 0.30° and 0.33°. That's 3% worse. Sideways it went from 0.081° to 0.088°, the tilt from 0.26° to 0.27°. By my rule that's too little. The size of the photo isn't what holds the network back, and I've saved myself a rebuild and a night.
<!-- end detail -->

## A trick that didn't help

With this loss, a patch that starts out wrong can learn to say "no idea", and then its error hardly pulls any more. Against that, [Seitzer et al., 2022](https://arxiv.org/abs/2203.09168) weigh each vote by its own σ. The reason sounded right, so I built it in. Later I checked: the same practice with it and without it, from two random starts each.

![How far off on new roads during practice, with the trick and without it](../docs/losses.svg)

<!-- begin ablation -->
| How far off on new roads, after 16,000 steps | first random start | second random start |
|---|---|---|
| the loss as it is in the book | 0.30° | 0.33° |
| each vote weighted by its σ | 0.33° | 0.35° |
<!-- end ablation -->

Both runs without the trick came out ahead, but not by much. If it changed nothing at all, luck alone would give that order in 1 of 6 cases, so this doesn't prove that it hurts. But a trick has to earn its place, and this one hasn't. The network in the blind test still has it inside, because it was frozen before I knew. The next one won't.

## Is a part of the error KITTI's?

<!-- begin lean -->
With nothing wrong, the network read 9 of 9 roads of 26 September as turned a little to the right, by 0.05° on average. The rules, which work in a completely different way, read all 9 of them so, by 0.07°. The one road of another day neither of them did. KITTI measured its sensors once for each day. If that day's measurement was a little off, then those two are right and my label is wrong. The blind test had 8 more roads of that day, and the plan said what they should show: both leaning to the right again. They did. The network read 7 of them to the right, by 0.04° on average, the rules all 8, by 0.07°. On the 11 roads of other days it was −0.01° and 0.02°. So a part of what I count as error is probably not theirs.
<!-- end lean -->
