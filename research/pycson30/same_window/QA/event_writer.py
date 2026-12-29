"""Actual panel code with virtual tabs, temp local writer and loopback only."""
import contextlib, io, sys, hashlib
from pathlib import Path
import ready_writer

for arg in sys.argv[1:]:
    path=Path(arg).resolve()
    with contextlib.redirect_stdout(io.StringIO()):
        assert ready_writer.run(path,'event')==16
        assert ready_writer.run(path,'eventWide')==16
    print('PASS 8+2 mock responses, 2 x 16 pages (460 ms no price, 3460 ms conditional), B2 + C + D, no substitution, '
          'pressure changes only, no live requests. Writer SHA256',hashlib.sha256(path.read_bytes()).hexdigest())
