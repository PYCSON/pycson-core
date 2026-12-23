"""Recover an archived source tree without extracting market data or running code."""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent


def digest(data):
    return hashlib.sha256(data).hexdigest()


def restore(name=None, target=None):
    if name is not None:
        dest = target.expanduser().resolve()
        if HERE.parents[2] in (dest, *dest.parents):
            raise ValueError("Use a new path outside this checkout")
    seen = set()
    found = set()
    recovered = []
    with ZipFile(HERE / "historical-sources.zip") as z:
        data = z.read("INDEX.tsv")
        if data != (HERE / "SOURCE_INDEX.tsv").read_bytes():
            raise ValueError("Index mismatch")
        for line in data.decode().splitlines():
            sha, record = line.split("  ", 1)
            package, rel = record.split("\t")
            content = z.read("objects/" + sha)
            if digest(content) != sha:
                raise ValueError(rel)
            seen.add(sha)
            found.add(package)
            if name == package:
                path = (dest / rel).resolve()
                if dest not in path.parents:
                    raise ValueError(rel)
                recovered.append((path, content))
    if name is None:
        print("Verified", len(seen), "distinct files across", len(found), "archives")
        for item in sorted(found):
            print(item)
    else:
        if not recovered:
            raise ValueError("No such source package")
        dest.mkdir(parents=True, exist_ok=False)
        for path, data in recovered:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as fp:
                fp.write(data)
        print("Recovered", len(recovered), "source files")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("name", nargs="?")
    cli.add_argument("destination", nargs="?", type=Path)
    args = cli.parse_args()
    if bool(args.name) != bool(args.destination):
        cli.error("Provide both the original package filename and a new destination")
    restore(args.name, args.destination)
