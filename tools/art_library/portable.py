"""Package only the verified launcher, public instructions and no artist data."""
import argparse
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]


GAME = (ROOT/"project.godot").exists()
RELEASE = ROOT/".art-cache/gallery/release"


def package(exe, output):
    output.mkdir(parents=True,exist_ok=True)
    dest=output/"Art Library.zip"
    with zipfile.ZipFile(dest,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as package:
        package.write(exe,"Art Library/Open Studio.exe")
        package.write(ROOT/("assets/Studio/AGENTS.md" if GAME else "AGENTS.md"),"Art Library/AGENTS.md")
        instructions=(ROOT/"tools/art_library/START.md").read_text(encoding="utf-8")
        package.writestr("Art Library/START HERE.md",instructions)
    with zipfile.ZipFile(dest) as archive:
        if len(archive.namelist())!=3 or archive.testzip():
            raise ValueError("Package integrity check failed.")
    return dest


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--exe",type=Path,default=(ROOT/"assets/Studio" if GAME else RELEASE)/"Open Studio.exe")
    parser.add_argument("--output",type=Path,default=RELEASE)
    args=parser.parse_args()
    print(package(args.exe,args.output))
