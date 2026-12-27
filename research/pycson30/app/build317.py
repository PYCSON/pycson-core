"""Rebuild from an explicit allowlist. Does not copy the local research database."""
from pathlib import Path
import sys

import build316
import build3161

FILES=[f for f in build3161.FILES if f not in ('Start3161.cmd','README3161.txt')]
FILES+='Start317.cmd README317.txt feed317.py fit317.py panel317.py'.split()

if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('python build317.py OUTPUT_DIRECTORY')
    print(build316.build(Path(sys.argv[1]),'PYCSON_3.17',FILES))
