# Camera–LiDAR alignment monitor

A 2° camera turn puts the orange LiDAR points beside the cyclists. I built a **C++17** monitor that estimates the rotation and flags persistent misalignment.

**[Try it in your browser](https://sadeeqgandalf.github.io/carla-knock-test/)** · [Run locally](ENGINEERING.md#run-it) · [Model and training](net/README.md) · [Full results](results/README.md)

[![Left: a simulated 2° camera turn puts the orange laser points beside two cyclists. Right: the model’s correction lines the points up with the cyclists.](docs/alignment.jpg)](https://sadeeqgandalf.github.io/carla-knock-test/)

<!-- begin deployment -->
I trained a **PyTorch** network by rotating **7,267 photos** and using each angle as the label. With **ONNX Runtime**, the 1.2 MB model took about **50 ms per frame** on two laptop CPU threads, including preprocessing.
<!-- end deployment -->

## Does it work on real roads?

<!-- begin outcome -->
I simulated 0.5° rotations on **19 held-out KITTI drives** from one car. The baseline matches image edges to jumps in LiDAR depth. It caught more turns than the network.

| Blind test | Edge matching | Neural net |
|---|---|---|
| 0.5° turns detected | 279/366 (76%) | 263/366 (72%) |
| Subset with ≥5 px shift | 265/281 (94%) | 243/281 (86%) |
| False alarms in 47 min | 2 | 2 |

After a [fix for older CPUs](net/README.md#the-same-file-another-answer), the bundled model detected **87%** of the ≥5 px subset and raised **3 false alarms** on the same drives.
<!-- end outcome -->

**Engineering notes:** [CARLA experiments](ENGINEERING.md#how-the-simulator-answers-the-question) · [How a black photo exposed a shortcut](net/README.md#the-first-one-cheated) · [When GPS mimicked camera tilt](knock/falling_car.md)

[Code: MIT](LICENSE) · [KITTI images and model weights: CC BY-NC-SA 3.0](ENGINEERING.md#data-and-licences)
