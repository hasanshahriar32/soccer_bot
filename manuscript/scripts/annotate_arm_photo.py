#!/usr/bin/env python3
"""Crop and annotate the clear HazBot robotic arm close-up with a matched hardware legend."""
from __future__ import annotations

import base64
import io
import json
import os
import subprocess
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
from pathlib import Path

from PIL import Image

BASE = Path(__file__).resolve().parents[1]
SRC = Path("/home/m4x1d/.gemini/antigravity/brain/6f690b9b-95dc-48e2-94b1-d3fdf8018aba/.user_uploaded/media_1798813321542_7fd39eb2.jpg")
OUT = BASE / "figures"
INK = "#253748"
MUTED = "#627483"
PALE = "#dce5eb"
RED = "#ac5c52"
EPOCH = str(int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp()))

# Crop around the complete laser-cut wooden arm (keeps gripper jaws, tall rear
# apex, MG90S turret, and cutout baseplate + standoffs; removes excess tile/wires).
CROP_BOX = (10, 250, 1450, 1545)  # 1440 x 1295 px
OX, OY = CROP_BOX[0], CROP_BOX[1]

# Coordinates below are measured on the (0, 250, 1490, 1545) fine grid and shifted by -OX.
ANNOTATIONS = [
    dict(id=1, title="Geared gripper", detail="Twin spur gears & serrated jaws",
         anchor=(235 - OX, 958), marker=(108, 1135), color=RED),
    dict(id=2, title="Gripper servo", detail="Blue micro-servo at wrist deck",
         anchor=(365 - OX, 815), marker=(140, 690), color=RED),
    dict(id=3, title="Elbow & forearm", detail="Scalloped bell-crank, twin bars",
         anchor=(405 - OX, 382), marker=(165, 225), color=RED),
    dict(id=4, title="Rear parallel link", detail="Diagonal 4-bar linkage rod",
         anchor=(865 - OX, 435), marker=(948, 250), color=RED),
    dict(id=5, title="Upper-link servo", detail="Blue servo with white horn",
         anchor=(945 - OX, 650), marker=(1188, 435), color=RED),
    dict(id=6, title="Boom servo", detail="MG90S driving boxed boom",
         anchor=(880 - OX, 955), marker=(622, 955), color=RED),
    dict(id=7, title="Swivel base", detail="Cutout deck on white standoffs",
         anchor=(1165 - OX, 1205), marker=(668, 1205), color=RED),
]


def main() -> None:
    im = Image.open(SRC).convert("RGB")
    crop = im.crop(CROP_BOX)
    cw, ch = crop.size
    # Downscale to 960 px wide for crisp print resolution (~300+ DPI at 2.4 in wide) and compact PDF size.
    scale_img = 960 / cw
    embed = crop.resize((960, round(ch * scale_img)), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    embed.save(buf, format="JPEG", quality=82, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    # Right-panel SVG total aspect 1.875 matches remaining width beside hazbot_arm_geometry.pdf (2.98 in) at h=2.20 in.
    vw = round(ch * 1.875)  # 2428
    vh = ch                 # 1295

    parts = [
        f'<rect x="0" y="0" width="{vw}" height="{vh}" fill="white"/>',
        f'<image x="0" y="0" width="{cw}" height="{ch}" href="data:image/jpeg;base64,{b64}"/>',
        f'<rect x="0" y="0" width="{cw}" height="{ch}" fill="none" stroke="{PALE}" stroke-width="4"/>',
    ]

    for a in ANNOTATIONS:
        ax, ay = a["anchor"]
        cx, cy = a["marker"]
        color = a["color"]
        ident = a["id"]
        assert 0 <= ax <= cw and 0 <= ay <= ch, f"anchor out of bounds: {a}"
        assert 0 <= cx <= cw and 0 <= cy <= ch, f"marker out of bounds: {a}"
        parts.extend([
            f'<path d="M{cx},{cy}L{ax},{ay}" stroke="white" stroke-width="14" stroke-linecap="round" fill="none"/>',
            f'<path d="M{cx},{cy}L{ax},{ay}" stroke="{color}" stroke-width="6.5" stroke-linecap="round" fill="none"/>',
            f'<circle cx="{ax}" cy="{ay}" r="10.5" fill="white" stroke="{color}" stroke-width="5"/>',
            f'<circle cx="{cx}" cy="{cy}" r="38" fill="{color}" stroke="white" stroke-width="6"/>',
            f'<text x="{cx}" y="{cy + 14}" text-anchor="middle" font-size="40" font-weight="700" fill="white">{ident}</text>',
        ])

    # Crisp hardware legend card filling x = cw+36 .. vw-4 so Fig. 4 spans 100% of \textwidth.
    lx = cw + 36
    lw = vw - lx - 4
    parts.extend([
        f'<rect x="{lx}" y="6" width="{lw}" height="{vh - 12}" rx="18" fill="#f7f9fb" stroke="{PALE}" stroke-width="4"/>',
        f'<text x="{lx + 42}" y="94" font-size="50" font-weight="700" fill="{INK}">LIVE ARM HARDWARE</text>',
        f'<text x="{lx + 42}" y="144" font-size="37" fill="{MUTED}">Callouts 1–7 match left diagram</text>',
        f'<line x1="{lx + 42}" y1="176" x2="{lx + lw - 42}" y2="176" stroke="{PALE}" stroke-width="4"/>',
    ])

    row_y0 = 262
    row_step = 144
    for i, a in enumerate(ANNOTATIONS):
        ry = row_y0 + i * row_step
        parts.extend([
            f'<circle cx="{lx + 72}" cy="{ry - 6}" r="31" fill="{RED}"/>',
            f'<text x="{lx + 72}" y="{ry + 7}" text-anchor="middle" font-size="35" font-weight="700" fill="white">{a["id"]}</text>',
            f'<text x="{lx + 126}" y="{ry - 12}" font-size="41" font-weight="700" fill="{INK}">{escape(a["title"])}</text>',
            f'<text x="{lx + 126}" y="{ry + 32}" font-size="34" fill="{MUTED}">{escape(a["detail"])}</text>',
        ])

    parts.append(
        f'<text x="{lx + 42}" y="{vh - 42}" font-size="31" fill="{MUTED}">Cropped prototype photo; wires left unaltered</text>'
    )

    phys_h = 2.20
    phys_w = phys_h * vw / vh
    svg_path = OUT / "hazbot_arm_photo.svg"
    svg_path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{phys_w:.4f}in" height="{phys_h:.4f}in" '
        f'viewBox="0 0 {vw} {vh}" role="img"><title>HazBot live robotic arm close-up</title>'
        f'<desc>Cropped close-up of the clear laser-cut wooden four-bar arm and geared gripper with numbered callouts 1 to 7 and legend.</desc>'
        f'<g font-family="Noto Sans,sans-serif">{"".join(parts)}</g></svg>\n',
        encoding="utf-8",
    )
    env = dict(os.environ, SOURCE_DATE_EPOCH=EPOCH)
    raw_pdf = OUT / "hazbot_arm_photo_raw.pdf"
    final_pdf = OUT / "hazbot_arm_photo.pdf"
    subprocess.run(["rsvg-convert", "--format=pdf1.5", "--output", str(raw_pdf), str(svg_path)], check=True, env=env)
    # Compact DCTDecode compression while keeping text/circles crisp vector objects.
    subprocess.run([
        "gs", "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.5",
        "-dColorImageResolution=220", "-dDownsampleColorImages=true",
        "-dColorImageDownsampleType=/Bicubic", "-dAutoFilterColorImages=false",
        "-dColorImageFilter=/DCTEncode", "-dJPEGQ=82",
        "-dNOPAUSE", "-dQUIET", "-dBATCH",
        f"-sOutputFile={final_pdf}", str(raw_pdf),
    ], check=True)
    raw_pdf.unlink(missing_ok=True)
    subprocess.run([
        "rsvg-convert", "--format=png", "--width=1650",
        "--output", str(OUT / "hazbot_arm_photo.png"), str(svg_path),
    ], check=True, env=env)

    meta = {
        "figure_stem": "hazbot_arm_photo",
        "source_file": SRC.name,
        "source_size_px": list(im.size),
        "crop_box_px": list(CROP_BOX),
        "crop_size_px": [cw, ch],
        "viewbox_px": [vw, vh],
        "dimensions_in": [round(phys_w, 4), round(phys_h, 4)],
        "pdf_bytes": final_pdf.stat().st_size,
        "annotations": ANNOTATIONS,
        "sha256": {ext: sha256((OUT / f"hazbot_arm_photo.{ext}").read_bytes()).hexdigest() for ext in ("svg", "pdf", "png")},
    }
    (BASE / "data/arm_photo_annotation.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"viewbox": [vw, vh], "pdf_bytes": meta["pdf_bytes"], "phys_in": meta["dimensions_in"]}))


if __name__ == "__main__":
    main()
