"""Build outside the repository. Default output cannot issue HTTP calls."""
import argparse
import gzip
import hashlib
import json
import shutil
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
APP = ROOT / "app"
RELEASE = "PYCSON_3_8_Windows"
GZ = {"sample", "pilot", "scout", "watch", "seed37", "seed38", "con", "old", "new"}


def check_file(path, name):
    text = (ROOT / "history/deliverables.sha256").read_text(encoding="utf8")
    hashes = {n: sha for sha, n in (r.split("  ", 1) for r in text.splitlines())}
    if hashlib.sha256(path.read_bytes()).hexdigest() != hashes[name]:
        raise ValueError("Expected the original " + name)


def build(destination, windows=None, replay=None):
    folder = destination.expanduser().resolve()
    if folder == REPO or REPO in folder.parents:
        raise ValueError("Choose a fresh directory outside the repository")
    if windows:
        check_file(windows, RELEASE + ".zip")
    if replay:
        check_file(replay, "PYCSON_38_replay.zip")
    folder.mkdir(parents=True, exist_ok=False)
    app = folder / "app"
    app.mkdir()
    for f in APP.iterdir():
        if f.is_file() and f.suffix in (".py", ".css", ".json", ".txt", ".cmd"):
            shutil.copyfile(f, app / f.name)
    shutil.copyfile(ROOT / "reports/PYCSON_38.html", app / "PYCSON_38.html")
    shutil.copyfile(ROOT / "reports/PYCSON_39.html", app / "PYCSON_39.html")
    shutil.copyfile(ROOT / "milestones/2026-12-23-pycson-3.9/aggregate39.json", folder / "aggregate39.json")
    shutil.copyfile(ROOT / "reports/PYCSON_310.html", app / "PYCSON_310.html")
    shutil.copyfile(ROOT / "milestones/2026-12-23-pycson-3.10/aggregate310.json", folder / "aggregate310.json")
    shutil.copyfile(ROOT / "reports/PYCSON_311.html", app / "PYCSON_311.html")
    shutil.copyfile(ROOT / "milestones/2026-12-23-pycson-3.11/aggregate311.json", folder / "aggregate311.json")
    shutil.copyfile(ROOT / "reports/PYCSON_312.html", app / "PYCSON_312.html")
    milestone = ROOT / "milestones/2026-12-23-pycson-3.12"
    shutil.copyfile(milestone / "aggregate312.json", folder / "aggregate312.json")
    shutil.copytree(milestone / "locks312", folder / "locks312")
    shutil.copyfile(ROOT / "reports/PYCSON_313.html", app / "PYCSON_313.html")
    shutil.copyfile(APP / "page313.tmpl", app / "page313.tmpl")
    milestone = ROOT / "milestones/2026-12-23-pycson-3.13"
    shutil.copyfile(milestone / "aggregate313.json", folder / "aggregate313.json")
    if windows:
        with ZipFile(windows) as src:
            for n in GZ:
                name = n + ".gz"
                (app / name).write_bytes(src.read(RELEASE + "/" + name))
    else:
        (app / "OFFLINE_ONLY").write_text("Reindexed inputs. No HTTP.", encoding="ascii")
        data = json.loads(gzip.decompress((ROOT / "offline.json.gz").read_bytes()))
        for name, cfg in data.items():
            if name not in {n + ".gz" for n in GZ}:
                raise ValueError("Unknown fixture")
            (app / name).write_bytes(gzip.compress(json.dumps(cfg).encode(), mtime=0))
    lab = folder / "lab"
    shutil.copytree(ROOT / "lab", lab, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(ROOT / "public-summary.json.gz", folder / "public-summary.json.gz")
    if replay:
        with ZipFile(replay) as src:
            for n in src.namelist():
                if Path(n).name == n and n.endswith(".gz"):
                    (lab / n).write_bytes(src.read(n))
    print("Workspace", folder)
    print("Mode", "original seed pools" if windows else "offline fixtures")
    print("Test from the app directory with python -m unittest test313 test312 test311 test310 test39 test381 test38 testfull38 test37" + (" test36" if windows else ""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--windows", type=Path, help="Original Windows ZIP, for the original pools and optional read-only collection")
    parser.add_argument("--replay", type=Path, help="Original 3.8 research ZIP, for the full market replay")
    args = parser.parse_args()
    build(args.destination, args.windows, args.replay)
