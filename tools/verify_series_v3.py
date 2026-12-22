"""Check paired ledger and trajectory provenance as rounds become available."""
import argparse
import sys
from collections import Counter
from time import monotonic, sleep

from mindtrace.archive import read_trace, save
from mindtrace.settings import HOME, ROOT
from mindtrace.replay import decode_packet, load
from tools.verify_v2 import verify


def index(addr, manifest):
    for p in manifest['players']:
        for f in read_trace(HOME/manifest['id']/(p['id']+'.gz'),decode=decode_packet):
            addr[manifest['id'],p['id'],f['tic']] = (p['uid'], f['self']['life'],
                len(f['events']),tuple(e['tic'] for e in f['events']),len(f['brain'].get('episodes',[])))


def run(model, through, wait, revision=False):
    from tools.hundred import check
    out = ROOT/'experiments'/'v3-live'/model
    if revision:
        out = out.parent/'revision'/model
    key = load(out/'progress.json')['career']
    addr, counts, previous = {}, Counter(), None
    ledger = HOME/'.careers'/key
    details = []
    for n in range(1,through+1):
        path = ledger/f'{n:08d}.json'
        until = monotonic()+wait
        while not path.is_file() and monotonic()<until:
            sleep(3)
        m = load(path)
        while not (HOME/m['id']/'manifest.json').exists() and monotonic()<until:
            sleep(.5)
        assert m['model']==model and m['career']==key
        check(m, previous)
        index(addr, m)
        report = verify(HOME/m['id'], addr)
        assert report['counts']['unresolved']==0, (n,report)
        counts.update(report['counts'])
        details.append(report)
        previous=m
        print(n, m['id'], dict(counts),flush=True)
        save(out/f'verified-{sys.platform}.json',dict(model=model,career=key,through=n,counts=counts,rounds=details))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('model',choices=['v2','v3-0','v3-15'])
    ap.add_argument('--through',type=int,default=100)
    ap.add_argument('--revision-check',action='store_true')
    ap.add_argument('--wait',type=int,default=0,help="maximum seconds to wait per round")
    args=ap.parse_args()
    run(args.model,args.through,args.wait,args.revision_check)
