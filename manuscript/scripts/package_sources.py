#!/usr/bin/env python3
"""Build an anonymous Overleaf source package from an explicit allowlist."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import shutil

BASE = Path(__file__).resolve().parents[1]
DEST = BASE / "submission/HazBot_IEEE_Overleaf.zip"


def main():
    selected = [BASE/"main.tex", BASE/"references.bib", BASE/"compile.sh"]
    for name in ("IEEEtran.cls", "IEEEtran.bst", "TEMPLATE_PROVENANCE.md"):
        if (BASE/name).exists():
            selected.append(BASE/name)
    selected.extend(sorted((BASE/"sections").glob("*.tex")))
    active = (
        "hazbot_architecture",
        "hazbot_mission",
        "hazbot_arm_geometry",
        "hazbot_prototype",
        "hazbot_front",
        "hazbot_dashboard",
        "hazbot_verification_results",
        "hazbot_subsystem_analytics",
    )
    for stem in active:
        for extension in ("pdf", "svg", "drawio"):
            asset = BASE/"figures"/f"{stem}.{extension}"
            if asset.exists():
                selected.append(asset)
    assert all(p.is_file() and not p.is_symlink() for p in selected)
    DEST.parent.mkdir(exist_ok=True)
    with ZipFile(DEST, "w", ZIP_DEFLATED) as archive:
        for path in selected:
            archive.write(path, path.relative_to(BASE).as_posix())
        archive.writestr(
            "OVERLEAF_README.txt",
            "HazBot: Architecture and Coordination Verification of a Raspberry Pi-Based Mobile Manipulator for Hazardous-Object Retrieval\n"
            "ICEEICT 2027 Paper ID: 2491 (Camera-Ready Revision, Phase 1 - Anonymous)\n"
            "Compile main.tex with pdfLaTeX (TeX Live + IEEEtran) and BibTeX, or run bash compile.sh.\n"
            "All six figures (including the 3-panel prototype strip, verification chart, and 4-panel analytics figure) are pre-rendered PDFs with embedded fonts.\n"
            "Runtime sources, credentials, private paths, and internal research notes are excluded.\n",
        )
    shutil.copyfile(DEST, BASE/"submission/SoccerBot_IEEE_Overleaf.zip")
    print(f"Created {DEST.relative_to(BASE)} ({DEST.stat().st_size:,} bytes; {len(selected)+1} files)")


if __name__ == "__main__":
    main()
