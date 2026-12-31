#!/usr/bin/env python3
"""Annotate the cropped HazBot robotic arm photograph in Fig. 2's exact SVG style."""
from __future__ import annotations

import base64
import io
import json
import os
import subprocess
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from PIL import Image

BASE = Path(__file__).resolve().parents[1]
SRC = Path("/home/m4x1d/.gemini/antigravity/brain/6f690b9b-95dc-48e2-94b1-d3fdf8018aba/.user_uploaded/media_1798736817741_84f123f9.jpg")
OUT = BASE / "figures"
RED = "#ac5c52"
BLUE = "#34799c"
EPOCH = str(int(datetime(2026, 12, 31, tzinfo=timezone.utc).timestamp()))

# Tight crop around the robotic arm assembly (removes right-side screen glare/cables
# and excess concrete while preserving full gripper jaws and wooden turret mount).
CROP_BOX = (10, 224, 556, 546)  # 546 x 322 px (aspect 1.696)
OX, OY = CROP_BOX[0], CROP_BOX[1]

# Anchors & marker positions in the (0, 200, 575, 555) inspection grid shifted to CROP_BOX.
ANNOTATIONS = [
    dict(id=1, title="GEARED GRIPPER", detail="Two opposing jaws and spur gears",
         anchor=(82 - OX, 492 - OY), marker=(42, 184), color=RED),
    dict(id=2, title="GRIPPER SERVO", detail="Wrist bracket and gripper servo body",
         anchor=(180 - OX, 432 - OY), marker=(112, 130), color=RED),
    dict(id=3, title="FOREARM LINKAGE", detail="Paired wooden links and elbow pivot",
         anchor=(232 - OX, 352 - OY), marker=(168, 56), color=RED),
    dict(id=4, title="UPPER PARALLEL LINK", detail="Top wooden four-bar boom link",
         anchor=(375 - OX, 256 - OY), marker=(342, 86), color=RED),
    dict(id=5, title="UPPER-LINK SERVO", detail="Blue servo driving top parallel link",
         anchor=(438 - OX, 332 - OY), marker=(454, 24), color=RED),
    dict(id=6, title="BOOM SERVO", detail="Lower servo inside wooden arm turret",
         anchor=(460 - OX, 445 - OY), marker=(362, 222), color=RED),
    dict(id=7, title="SWIVEL BASE MOUNT", detail="Wooden turntable deck on chassis",
         anchor=(405 - OX, 505 - OY), marker=(318, 280), color=RED),
]


def main() -> None:
    im = Image.open(SRC).convert("RGB")
    crop = im.crop(CROP_BOX)
    w, h = crop.size
    buf = io.BytesIO()
    crop.save(buf, format="JPEG", quality=88, optimize=True)
    jpeg_bytes = buf.getvalue()
    b64 = base64.b64encode(jpeg_bytes).decode("ascii")

    parts = [f'<image x="0" y="0" width="{w}" height="{h}" href="data:image/jpeg;base64,{b64}"/>']
    for a in ANNOTATIONS:
        ax, ay = a["anchor"]
        cx, cy = a["marker"]
        color = a["color"]
        ident = a["id"]
        assert 0 <= ax <= w and 0 <= ay <= h, f"anchor out of bounds: {a}"
        assert 0 <= cx <= w and 0 <= cy <= h, f"marker out of bounds: {a}"
        parts.extend([
            f'<path d="M{cx},{cy}L{ax},{ay}" stroke="white" stroke-width="5" stroke-linecap="round" fill="none"/>',
            f'<path d="M{cx},{cy}L{ax},{ay}" stroke="{color}" stroke-width="2.4" stroke-linecap="round" fill="none"/>',
            f'<circle cx="{ax}" cy="{ay}" r="3.8" fill="white" stroke="{color}" stroke-width="1.8"/>',
            f'<circle cx="{cx}" cy="{cy}" r="14" fill="{color}" stroke="white" stroke-width="2.2"/>',
            f'<text x="{cx}" y="{cy + 5}" text-anchor="middle" font-size="14" font-weight="700" fill="white">{ident}</text>',
        ])

    phys_w = 3.42
    phys_h = phys_w * h / w
    svg_path = OUT / "hazbot_arm_photo.svg"
    svg_path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{phys_w:.4f}in" height="{phys_h:.4f}in" '
        f'viewBox="0 0 {w} {h}" role="img"><title>HazBot robotic arm close-up</title>'
        f'<desc>Cropped close-up of the wooden articulated arm and geared two-jaw gripper with numbered callouts.</desc>'
        f'<g font-family="Noto Sans,sans-serif">{"".join(parts)}</g></svg>\n',
        encoding="utf-8",
    )
    env = dict(os.environ, SOURCE_DATE_EPOCH=EPOCH)
    subprocess.run(
        ["rsvg-convert", "--format=pdf1.5", "--output", str(OUT / "hazbot_arm_photo.pdf"), str(svg_path)],
        check=True, env=env,
    )
    subprocess.run(
        ["rsvg-convert", "--format=png", f"--width={w*2}", f"--height={h*2}",
         "--output", str(OUT / "hazbot_arm_photo.png"), str(svg_path)],
        check=True, env=env,
    )
    meta = {
        "figure_stem": "hazbot_arm_photo",
        "source_size_px": list(im.size),
        "crop_box_px": list(CROP_BOX),
        "output_size_px": [w, h],
        "dimensions_in": [round(phys_w, 4), round(phys_h, 4)],
        "pdf_bytes": (OUT / "hazbot_arm_photo.pdf").stat().st_size,
        "annotations": ANNOTATIONS,
        "sha256": {ext: sha256((OUT / f"hazbot_arm_photo.{ext}").read_bytes()).hexdigest() for ext in ("svg", "pdf", "png")},
    }
    (BASE / "data/arm_photo_annotation.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"size": [w, h], "pdf_bytes": meta["pdf_bytes"], "phys_in": meta["dimensions_in"]}))


if __name__ == "__main__":
    main()
