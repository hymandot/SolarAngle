import argparse
import importlib.metadata
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"


def copy_notices(directory):
    destination = directory / "third-party-licenses"
    destination.mkdir(exist_ok=True)
    names = {
        line.split("==")[0]
        for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip()
    } | {"pyinstaller", "pyinstaller-hooks-contrib"}
    for name in sorted(names):
        distribution = importlib.metadata.distribution(name)
        for file in distribution.files or []:
            if "license" not in file.name.lower() and "copying" not in file.name.lower():
                continue
            original = distribution.locate_file(file)
            if original.is_file():
                relative = destination / name / file
                relative.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(original, relative)
    shutil.copytree(ROOT / "legal", destination / "upstream", dirs_exist_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", action="store_true")
    args = parser.parse_args()
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--distpath",
            str(DIST),
            "--workpath",
            str(ROOT / "build"),
            str(ROOT / "SolarAngle.spec"),
        ],
        cwd=ROOT,
        check=True,
    )
    directory = DIST / "SolarAngle"
    for name in (
        "README.md",
        "QUICK_START.md",
        "TECHNICAL_PAPER.md",
        "LICENSE",
        "THIRD_PARTY_NOTICES.md",
    ):
        shutil.copy2(ROOT / name, directory)
    shutil.copytree(ROOT / "examples", directory / "examples", dirs_exist_ok=True)
    reports = directory / "verification"
    reports.mkdir(exist_ok=True)
    for name in ("denver.json", "cape-town.json", "stress.json"):
        shutil.copy2(ROOT / "verification" / name, reports)
    copy_notices(directory)
    if args.archive:
        target = "Windows-x64" if sys.platform == "win32" else "Linux-x64"
        zip_path = shutil.make_archive(
            str(DIST / f"SolarAngle-{target}"), "zip", root_dir=DIST, base_dir="SolarAngle"
        )
        print(zip_path)


if __name__ == "__main__":
    main()
