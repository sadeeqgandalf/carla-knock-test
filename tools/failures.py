#!/usr/bin/env python3
"""Where the light came on for nothing in the third blind test: two places for the network, two for the rules. Writes docs/failures.jpg.

    python tools/failures.py --data ~/datasets/kitti_long

The numbers of the checks are in results/blind3: see `exceeds` in network/2011_09_26_drive_0086.csv and the others.
"""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PLACES = (("Network: a lane between hedges and wire fences, in glaring sun", "2011_09_26", "0086", 500), ("Network: a sunny road behind a truck", "2011_09_26", "0036", 420),
          ("Rules: a motorway, where every edge runs along the road", "2011_10_03", "0042", 320), ("Rules: a bus that fills a third of the photo", "2011_09_26", "0101", 650))
WIDE, HIGH, GAP, TITLE = 900, 272, 24, 46

if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--data", type=Path, required=True)
    a = a.parse_args()
    fonts = [f for f in ("/usr/share/fonts/truetype/ubuntu/Ubuntu[wdth,wght].ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf") if Path(f).exists()]
    font = ImageFont.truetype(fonts[0], 28) if fonts else ImageFont.load_default(28)
    sheet = Image.new("RGB", (2 * WIDE + 3 * GAP, 2 * (HIGH + TITLE + GAP) + GAP // 2), "#0f1112")
    draw = ImageDraw.Draw(sheet)
    for i, (words, day, drive, photo) in enumerate(PLACES):
        x, y = GAP + i % 2 * (WIDE + GAP), GAP // 2 + i // 2 * (HIGH + TITLE + GAP)
        draw.text((x, y + 6), words, font=font, fill="#5cc8ff" if i < 2 else "#7fd6a4")
        sheet.paste(Image.open(a.data / day / f"{day}_drive_{drive}_sync/image_02/data/{photo:010d}.png").resize((WIDE, HIGH), Image.LANCZOS), (x, y + TITLE))
    sheet.save(Path(__file__).resolve().parent.parent / "docs/failures.jpg", quality=84, optimize=True)
