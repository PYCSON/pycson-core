"""Reproduce the two observation paths with synthetic rows and temporary files."""
from pathlib import Path
import argparse
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OBS = ROOT.parent / "observer"
WRITERS = [OBS / "fixtures" / name / "journal316.py" for name in ("legacy317", "base327")]


def run(*args, cwd=ROOT, capture=False):
    return subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE if capture else None,
                          check=True).stdout


def compare(script, report, *args):
    actual = run(sys.executable, "-B", HERE / script, *args, capture=True)
    if json.loads(actual) != json.loads((HERE / report).read_bytes()):
        raise SystemExit("Unexpected output for " + report)
    print("PASS", report)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true", help="Include all observer, B/C/D and audit suites")
    opt = parser.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    for path in sorted((ROOT / "Panel").glob("*.js")):
        run("node", "--check", path)
    run(sys.executable, "-B", "-m", "unittest", "discover", "-s", "QA",
        "-p", "test_*.py" if opt.all else "test_calibration.py")
    compare("test_calibration.py", "calibration_result.json")
    compare("clock_writer.py", "clock_writer.json", *WRITERS)
    for path in WRITERS:
        run(sys.executable, "-B", HERE / "resume.py", path)
    if opt.all:
        run(sys.executable, "-B", "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py", cwd=OBS)
        for market in ("csfloat", "youpin"):
            root = ROOT.parent / "audits" / market
            files = sorted((root / "QA").glob("*.test.cjs"))
            if not files:
                raise SystemExit("Missing audit suite")
            run("node", "--test", *files, cwd=root)
    print("PASS synthetic fixtures only. Zero market windows.")


if __name__ == "__main__":
    main()
