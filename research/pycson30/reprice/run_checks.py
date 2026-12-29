"""Repeat just the repricing tests. All feeds are fixtures."""
from pathlib import Path
import json,subprocess,sys

root=Path(__file__).resolve().parent
obs=root.parent/'observer'


def run(*args,read=False):
    return subprocess.run(args,cwd=root,check=True,stdout=subprocess.PIPE if read else None).stdout


if __name__=='__main__':
    if not __debug__:raise SystemExit('Enable Python assertions')
    run(sys.executable,'-B','-m','unittest','discover')
    run(sys.executable,'-B','test_readpool.py','--writers',obs/'fixtures/legacy317/journal316.py',
        obs/'fixtures/base327/journal316.py',obs/'journal316.py')
    got=run(sys.executable,'-B','compare_writer.py',read=True)
    assert json.loads(got)==json.loads((root/'comparison.json').read_bytes())
    for p in sorted((root/'domestic/Panel').glob('*.js')):
        run('node','--check',p)
    run('node','--test',*sorted((root/'domestic/QA').glob('*.test.cjs')))
    print('PASS: model-only differential, original prices and withdrawal. Zero real observations.')
