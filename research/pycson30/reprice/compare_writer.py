"""Same fixture through the observer's real parser and SQLite writer. No network."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import pricecut as pc
import test_wax as fixture
import journal316 as j


def compare(rise=False):
    with TemporaryDirectory() as d:
        folder=Path(d)
        base=1800000000000
        journal=j.Journal(folder,True,60)
        try:
            for r in range(4):
                t=base+60000*r
                asks=[dict(name='StatTrak™ '+('UMP-45 | Neo-Noir (Well-Worn)' if k<5 else 'AUG | Death by Puppy (Field-Tested)'),
                    id=str(9000+k),wear=(.4 if k<5 else .16)+k*.00001,
                    mills=2700,delivery='instant',paint=55,seed=29) for k in range(10)]
                if not r: asks[-1]['mills']+=6000
                if rise and r==2: asks[-1]['mills']+=1
                captured,_=fixture.sample(t,'ordinary',r)
                traffic=[dict(kind='traffic',ts=(t+k)/1000,invalid=0,seen=1) for k in range(-2000,58000,5000)]
                journal.batch([dict(kind='asks',ts=t/1000,data=dict(started=(t-2000)/1000,
                    ended=t/1000,rows=asks,coverage={},calls=2)),*traffic,
                    dict(kind='bids',ts=(t+27000)/1000,data=captured)])
            journal.db.commit()
            with pc.cue.read(folder/j.DB) as db:
                old=pc.wx.Track(1)
                old.accept(db,4)
                report=pc.sweep(db,base,base+500000)
                lock=report['first_lock_or_interruption']
                assert old.report['status']=='no_ten',old.report['status']
                assert lock and lock['locked'],report['status']
                assert lock['status']==('original_lost' if rise else 'D_observed'),lock['status']
                assert lock['stress_pressure'] is (not rise)
                assert lock['reprice']['stage_crossed'] and lock['reprice']['stress_crossed']
                return dict(unchanged_observer=old.report['status'],pricecut=lock)
        finally:
            journal.close()


if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,real_windows_added=0,constant=compare(),rise_one_mill=compare(True)),indent=2))
