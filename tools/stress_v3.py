"""Controlled probes using the pre-V3 authored inputs and the shipped evaluator."""
import csv
import math
from itertools import cycle, islice, product
from pathlib import Path

from mindtrace.growth import progress, evaluate
from tools.audit_rewards import CASES


ROOT = Path(__file__).resolve().parents[1]/'experiments'/'v3-live'/'stress'
POLICIES = ('square-product/2','original','linear','additive','fixed')


def sample(start, case, policy):
    p, done, effort, intent, cost = CASES[case]
    reward = progress(p*100,done,linear=policy=='linear')
    return evaluate(start,reward,effort,intent,cost,policy)


def trajectory(start, inputs, policy):
    d = start
    times = {90:0 if d>=.9 else None,100:0 if d==1 else None}
    clips = stalls = 0
    for n, key in enumerate(inputs,1):
        v = sample(d,key,policy)
        d = v['after']
        for level in times:
            if d>=level/100 and times[level] is None:
                times[level]=n
        clips += int(v['clipped'])
        stalls += int(v['stalled'])
    return dict(end=d,first90=times[90],first100=times[100],clipped=clips,stalled=stalls)


def save(name,rows):
    with (ROOT/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    ROOT.mkdir(parents=True,exist_ok=True)
    examples = [dict(case=k,**sample(start,k,policy)) for k,start,policy in
                product(CASES,(0.,.15,.9,.99,math.nextafter(1.,0.),1.),POLICIES)]
    save('examples',examples)
    rows=[]
    for start, policy, rounds in product((0.,.15,.9,.99,1.),POLICIES,(100,400)):
        repeat = 3*rounds
        inputs = dict(mixed=islice(cycle('ABCDEF'),repeat),success='C'*repeat,
                      reverse='C'*(repeat//2)+'F'*(repeat//2),
                      late='F'*(repeat//2)+'C'*(repeat//2),
                      failure='F'*repeat,idle=['idle']*repeat)
        for k,seq in inputs.items():
            rows.append(dict(start=start,policy=policy,rounds=rounds,pattern=k,
                             **trajectory(start,seq,policy)))
    save('trajectories',rows)


if __name__=='__main__':
    main()
