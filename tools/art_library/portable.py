"""Verify and stage the single Windows launcher without shipping any adjacent files."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
from updates import VERSION, asset_name

ROOT = Path(__file__).resolve().parents[2]


RELEASE = ROOT/".art-cache/gallery/release"


def package(exe, output):
    output.mkdir(parents=True,exist_ok=True)
    dest=output/asset_name(VERSION)
    with tempfile.TemporaryDirectory(dir=output) as folder:
        candidate=Path(folder)/dest.name
        shutil.copyfile(exe,candidate)
        subprocess.run([candidate.resolve(),"--verify-update",VERSION],cwd=folder,
                       check=True,timeout=45,creationflags=subprocess.CREATE_NO_WINDOW)
        if dest.resolve()!=exe.resolve():
            candidate.rename(dest)
    return dest


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--exe",type=Path)
    parser.add_argument("--output",type=Path,default=RELEASE)
    args=parser.parse_args()
    dest=package(args.exe or args.output/asset_name(VERSION),args.output)
    print(dest,hashlib.sha256(dest.read_bytes()).hexdigest())
