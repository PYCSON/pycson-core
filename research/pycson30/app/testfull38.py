"""Test 1650-row configuration with deterministic mocks. No network."""
import test38 as ft
from run38 import *
import unittest
from time import perf_counter
class Size38(unittest.TestCase):
 def test_pool(self):
    for m in ['Cla_Normal','AltCla','AltMil','AltRes']:
        t=ft.Test38();d=t.snap(m);s=d['samples'][0];v=SEED[m];ids=v['ref']['cash']
        for i in v['d']:
            if i not in ids:s['frame']['d'][str(len(s['frame']['d'])+1)]=v['d'][i][:3]
        for k,b in s['books'].items():
            for j,a in enumerate(b['unknown_quotes']):
                a['price']=[20600,20000,19600][j]
        tm=perf_counter()
        h=analyse(d)
        self.assertEqual(len(h[0]['active']),1650);self.assertIn('捡漏',page(h))
        print(m,len(h[0]['menu']),round(perf_counter()-tm,2),flush=True)
if __name__=='__main__':unittest.main()
