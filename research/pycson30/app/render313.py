"""Build a self-contained offline report. Input is the checked aggregate."""
from pathlib import Path
import json,sys
def build(aggregate,output):
    d=json.loads(Path(aggregate).read_text('utf8'))
    assert d['version']=='3.13'
    src=Path(__file__).with_name('page313.tmpl').read_text('utf8')
    payload=json.dumps(d,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')
    Path(output).write_text(src.replace('@@DATA@@',payload),encoding='utf8')
if __name__=='__main__':build(*sys.argv[1:])
