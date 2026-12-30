"""No live market IO. Adversarial first-page buyer and quantity tests."""
import json
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import focusbook as f


def order(i,**kw):
    return dict(id=i,by=f'abcdefab-1234-4321-abcd-{i:012d}',price=33000,name=f.OUTPUTS[0],
                amount=2,filled=1,filters=None,game='csgo',allow_trade_locked=False)|kw


class First(unittest.TestCase):
    def test_separate_databases(self):
        import main
        for args,db,out in [([], 'Market316','Reports'),(['--repeat8'],'Market316','Reports'),
                            (['--repeat8-319'],'Market319','Reports319')]:
            path,dest=main.locations(args)
            self.assertEqual((path.parent.name,dest.name),(db,out))

    def test_shapes(self):
        rows=[order(i) for i in range(1,6)]
        rows+=[order(6,by=rows[0]['by'].upper())]
        rows+=[order(i,by=v) for i,v in enumerate((None,' ',44,False,'hidden'),7)]
        rows.append(order(12))
        del rows[-1]['by']
        stats=f.first_page(rows,set())
        f.validate(stats)
        self.assertEqual(stats[0]['accounts'],5)
        self.assertEqual(stats[0]['remaining'],6)
        for k in f.SHAPES:
            self.assertEqual(stats[0]['after_'+k],6 if k=='uuid' else 1)
        self.assertNotIn('abcdefab',json.dumps(stats))

    def test_reasons(self):
        page=[order(1),order(2,filled=2),order(3,filters={'float_max':.2}),
              order(4,allow_trade_locked='false'),order(5,unknown=True),order(6,amount=True)]
        stats=f.first_page(page,{1})
        f.validate(stats)
        self.assertEqual([stats[0][k] for k in ('own','conditional','invalid','accounts')],[1,1,4,0])
        stats[0]['accounts']=1
        with self.assertRaises(ValueError):f.validate(stats)

    def test_duplicate_or_overflow(self):
        for page in ([order(1),order(1)],[order(i+1) for i in range(101)]):
            with self.assertRaises(ValueError):f.first_page(page,set())
