"""Rebuild using only public modules and the pinned pure Python dependency."""
import sys
from pathlib import Path

import build316

FILES=[f for f in build316.FILES if f!='Start316.cmd']
FILES+='Start3161.cmd README3161.txt pair316.py fit316.py study316.py panel316.py'.split()

if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('python build3161.py OUTPUT_DIRECTORY')
    print(build316.build(Path(sys.argv[1]),'PYCSON_3.16.1',FILES))
