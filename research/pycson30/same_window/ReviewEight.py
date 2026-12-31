"""Read one identified FocusClose / FocusRecheck scan, without running the collector."""
from pathlib import Path
import argparse
import json
import sqlite3
import focusbook
from verify import check


def review(folder, session, scan):
    check(type(session) is int and type(scan) is int and session>0 and scan>=4)
    with focusbook.cue.read(folder/'observations316.sqlite3') as db:
        check(db.execute('select sid,kind from scan where seq=?',(scan,)).fetchone()==(session,'bids'))
        report=focusbook.assess(db,scan)
        check(report and report['session']==session and report['scan']==scan)
        return dict(session=session,scan=scan,observation='replay_only',independent_samples_added=0,
                    anchor8=report.get('anchor8'),page5=report.get('page5'),
                    retained=report.get('retained'),
                    pair_status=report.get('pair4',{}).get('status',report['status']))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('market319',type=Path)
    parser.add_argument('session',type=int)
    parser.add_argument('scan',type=int)
    args=parser.parse_args()
    try:
        print(json.dumps(review(args.market319,args.session,args.scan),indent=2))
    except (focusbook.cue.Stop,sqlite3.Error,ValueError,KeyError,TypeError,OverflowError,OSError):
        parser.exit(1,'No verified scan. Check the folder, session and scan.\n')
