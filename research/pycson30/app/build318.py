"""Rebuild the distribution with no user observations."""
from pathlib import Path
import sys
import build316
import build317

FILES=[f for f in build317.FILES if f not in ('Start317.cmd','README317.txt')]
FILES+='Start318.cmd README318.txt feed318.py pulse318.py panel318.py'.split()

if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('python build318.py OUTPUT_DIRECTORY')
    print(build316.build(Path(sys.argv[1]),'PYCSON_3.18',FILES))
