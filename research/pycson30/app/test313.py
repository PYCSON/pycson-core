"""No network, no credentials."""
from pathlib import Path
import tempfile,unittest,json
from unittest.mock import patch
import window313,test39
from review313 import *
class Test313(unittest.TestCase):
    def test_seven(self):
        src=test39.T39();d=src.sample('MixST')
        for _ in range(6):d['samples'].append(src.later(d['samples'][-1],10))
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);p=root/'snapshot.json'
            p.write_text(json.dumps(d))
            with patch.object(collector,'request_once',side_effect=AssertionError('offline')):
                result=window313.calculate(p,root)
            page=result.read_text('utf8')
            self.assertIn('第三笔有价',page);self.assertIn('当前为 StatTrak',page)
            self.assertIn('1.00 小时',page)
            self.assertNotIn('LOCAL-FAKE-STRING',page)
    def test_bad(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);p=root/'paper313.json';p.write_text('{"kind":"paper313"}')
            with self.assertRaises(ValueError):window313.calculate(p,root)
            self.assertFalse(list(root.glob('*.html')))
if __name__=='__main__':unittest.main()
