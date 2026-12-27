"""Rebuild the distribution with no user observations."""
from pathlib import Path
import sys
import build316
import build318

FILES=[f for f in build318.FILES if f not in ('Start318.cmd','README318.txt')]
FILES+='Start319.cmd README319.txt pulse319.py panel319.py'.split()

if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('python build319.py OUTPUT_DIRECTORY')
    print(build316.build(Path(sys.argv[1]),'PYCSON_3.19',FILES))
