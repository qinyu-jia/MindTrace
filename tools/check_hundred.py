"""Incremental validation of original perceptions, choices, controls and carryover."""
from time import sleep
from mindtrace.archive import save, read_trace
from mindtrace.career import read
from mindtrace.settings import HOME,ROOT
from tools.verify_v2 import verify

OUT = ROOT/'experiments'/'hub100'


def main():
    key=read(OUT/'progress.json')['career']
    audits=OUT/'verification'
    audits.mkdir(exist_ok=True)
    addresses={}
    for n in range(1,101):
        path=HOME/'.careers'/key/f'{n:08}.json'
        for _ in range(180):
            if path.exists() and (HOME/read(path)['id']/'manifest.json').exists():
                break
            sleep(1)
        m=read(path)
        folder=HOME/m['id']
        for p in m['players']:
            for f in read_trace(folder/(p['id']+'.gz')):
                addresses[m['id'],p['id'],f['tic']]=p['uid'],f['self']['life'],len(f['events'])
        result=audits/f'{n:03}.json'
        if not result.exists():
            report=verify(folder,addresses)
            assert not report['counts'].get('unresolved'),report['counts']
            save(result,report)
            print(n,m['id'],report['counts'],flush=True)


if __name__=='__main__':
    main()
