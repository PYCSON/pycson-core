"""Artificial offline documents only. No network, no session or account data."""
import io,sys,json,unittest
from contextlib import redirect_stdout
from datetime import datetime,timezone
from email.utils import format_datetime
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import eco_depth as e
from focusbook import OUTPUTS

T=1700000000
def page(i):
    rows=['<tr>'+''.join('<th>'+s+'</th>' for s in e.HEADER)+'</tr>']
    for k in range(5):
        rows.append(f'<tr><td>{e.PRODUCTS[i]}</td><td><a href="/html/person/store.html?UserID={990000+k}">same</a></td><td>2</td><td>￥{50-k}.00</td><td>供应</td></tr>')
    return '<table>'+''.join(rows)+'</table>'


def sample():
    entries=[]
    for n in range(8):
        i=n%4
        dt=datetime.fromtimestamp(T+2+n*2,tz=timezone.utc)
        url=e.HOST+f'/goods/730-{e.IDS[i]}-1-laypagebuy-0-1.html'
        entries.append(dict(startedDateTime=dt.isoformat(),time=350,request=dict(method='GET',url=url),
                            response=dict(status=200,headers=[dict(name='date',value=format_datetime(dt))],
                                          content=dict(mimeType='text/html',text=page(i)))))
    return dict(log=dict(entries=entries))


def anchor():
    t=T*1000
    mid=dict(status='visible',begin=t+9000,end=t+9500,base=dict(held=8,failed={}))
    return dict(latest=dict(session=1,scan=6,products=list(OUTPUTS),status='depth_unproven',
                retained=8,available_at_B=9,losses={},ask_start_ms=t,ask_end_ms=t+400,
                bid_end_ms=t+20000,watermark_ms=t+20100,pair4=dict(midpoint=mid)))


class Eco(unittest.TestCase):
    def test_visible_only(self):
        r=e.diagnose(sample(),anchor())
        self.assertEqual(r['matched_clock']['scan'],6)
        self.assertTrue(r['all_four_repeat_five_links'])
        self.assertEqual(r['verified_buyers'],0)
        self.assertIsNone(r['net_ev_usd'])
        self.assertFalse(r['original_orders_verified'])
        self.assertTrue(all(p['unchanged_visible_book'] for p in r['products']))
        self.assertNotIn('990000',json.dumps(r))
        self.assertIsNone(e.diagnose(sample())['matched_clock'])

    def test_marginal_wear(self):
        rows=[(e.PRODUCTS[1]+'磨损：0.16-0.18','x','1','￥30.00')]
        self.assertEqual(e.screen(1,rows)[0]['excluded_and_plain'],{'wear_disjoint':1})

    def test_no_promotion(self):
        for a,b in [('990000','990001'),('990000','990009'),('￥50.00','￥51.00'),
                    ('>2<','>3<'),('>2<','>0<'),('UserID','orderId'),('>格','>支持预售格'),
                    ('(久经沙场)','(久经沙场)未知'),('html/person','other/person')]:
            log=sample()
            data=log['log']['entries'][4]['response']['content']
            data['text']=data['text'].replace(a,b)
            self.assertFalse(e.diagnose(log)['all_four_repeat_five_links'],a)

    def test_replay_and_cache(self):
        for case in ('age','hit','old','redirect','duplicate','overlap','challenge','extra','post','wrong'):
            log=sample()
            items=log['log']['entries']
            first=items[0]
            res=first['response']
            if case=='age':res['headers'].append(dict(name='Age',value='1'))
            if case=='hit':res['headers'].append(dict(name='X-Cache',value='HIT'))
            if case=='old':res['headers']=items[1]['response']['headers']
            if case=='redirect':res['status']=302
            if case=='duplicate':items[6]=items[5]
            if case=='extra':items.append(first)
            if case=='overlap':first['time']=10000
            if case=='challenge':res['content']['text']='Verification'
            if case=='post':first['request']['method']='POST'
            if case=='wrong':res['content']['text']=page(2)
            with self.assertRaises(ValueError,msg=case):e.diagnose(log)

    def test_anchor(self):
        for k,x in [('retained',7),('ask_end_ms',T*1000+2000),('watermark_ms',T*1000),
                    ('bid_end_ms',T*1000+16350),('status','gap'),('losses',{'gone':1})]:
            a=anchor()
            a['latest'][k]=x
            with self.assertRaises(ValueError):e.diagnose(sample(),a)

    def test_closed(self):
        with TemporaryDirectory() as d,redirect_stdout(io.StringIO()) as s:
            path=Path(d)/'bad.har'
            path.write_text('private-input')
            self.assertEqual(e.main(path),1)
            self.assertNotIn('private-input',s.getvalue())
