"""Pre-V3 controlled stress tests. Does not import the live brain."""
import csv
from itertools import product
from pathlib import Path
from random import Random
from statistics import mean, pstdev

OUT = Path(__file__).resolve().parents[1]/"experiments"/"v3-rewards"


def save(name, rows):
    rows = list(rows)
    OUT.mkdir(exist_ok=True)
    with (OUT/name).open("w",encoding="utf-8-sig",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


CURVES = ("linear","square")
MODES = ("add","multiply")
# Progress, personally killed, effort, intent participation, cost.
CASES = {
    "A": (.05, True, .10, .20, .02),
    "B": (.65, True, .80, .10, .15),
    "C": (1., True, .90, .90, .20),
    "D": (1., True, .90, .90, 1.),
    "E": (.95, False, .90, .90, .35),
    "F": (0., False, .10, .90, .90),
    "accidental": (.05, True, 0., 0., 0.),
    "futile": (0., False, 1., 1., 0.),
    "idle": (0., False, 0., 0., 0.),
}
RATES = (.001,.003,.006,.012)


def reward(p, killed, curve):
    if not 0 <= p <= 1:
        raise ValueError(p)
    if curve == "square":
        return .5+.5*(1-(1-p)**2) if killed else .8*p*p
    if curve == "linear":
        return .5+.5*p if killed else .8*p
    raise ValueError(curve)


def components(case, curve, mode):
    p, killed, effort, intent, cost = case
    r = reward(p,killed,curve)
    base = r*(.2+effort)
    if mode == "multiply":
        extra = base*.5*intent
    elif mode == "add":
        extra = .5*intent*effort
    else:
        raise ValueError(mode)
    frustration = intent*effort*(1-r)
    return r,base,extra,frustration,cost


def effects(case, curve, mode):
    _,base,extra,f,c = components(case,curve,mode)
    return base+extra,f+c


def step(d, terms, rate):
    positive, negative = terms
    return min(1.,max(0.,d+rate*(positive-negative*(1-d))))


def cases():
    for curve,mode,name,d in product(CURVES,MODES,CASES,(0.,.15,.5,.9,.99,1.)):
        case = CASES[name]
        r,b,x,f,c = components(case,curve,mode)
        yield dict(curve=curve,mode=mode,case=name,start=d,p=case[0],kill=int(case[1]),
                   effort=case[2],intent=case[3],cost=c,R=r,base=b,extra=x,
                   frustration=f,meaning=b+x-(f+c)*(1-d),
                   threshold=1-(b+x)/(f+c) if f+c else "",next_at_003=step(d,(b+x,f+c),.003))


def sensitivity():
    # Vary cost, success progress and effort together on a full grid; no outcome probabilities.
    for curve,mode,killed,d in product(CURVES,MODES,(True,False),(.15,.5,.9)):
        signs = []
        for p,e,i,c in product((.05,.5,.95,1.),(.1,.5,.9),(.1,.5,.9),(.1,.5,1.)):
            pos,neg=effects((p,killed,e,i,c),curve,mode)
            signs.append(pos-neg*(1-d))
        yield dict(curve=curve,mode=mode,kill=int(killed),start=d,n=len(signs),
                   positive=sum(s>1e-12 for s in signs),negative=sum(s< -1e-12 for s in signs),
                   tied=sum(abs(s)<=1e-12 for s in signs))


def schedules():
    # Treat 3 evaluations/round as a scale probe; real episode frequency is unknown.
    return {"mixed":"ABCDEF"*50, "high":"CCC"*100, "failed":"EFF"*100,
            "reversal":"C"*150+"F"*150, "late":"F"*150+"C"*150,
            "balanced":"CF"*150}


def trajectory(seq, table, start, rate):
    d=start
    yield d
    for tag in seq:
        d=step(d,table[tag],rate)
        yield d


def careers():
    for curve,mode in product(CURVES,MODES):
        table={k:effects(case,curve,mode) for k,case in CASES.items()}
        for (name,seq),d,rate in product(schedules().items(),(0.,.15,.9),RATES):
            v=list(trajectory(seq,table,d,rate))
            yield dict(curve=curve,mode=mode,scenario=name,start=d,rate=rate,
                       **{f"round{n}":v[3*n] for n in (1,10,25,50,75,100)},
                       first90=next((i for i,x in enumerate(v) if x>=.9),None),
                       first100=next((i for i,x in enumerate(v) if x==1),None))


def inflation():
    # Four exchangeable preference channels, not calibrated to individual drive types.
    for curve,mode in product(CURVES,MODES):
        table={k:effects(case,curve,mode) for k,case in CASES.items()}
        for rate in RATES:
            rng=Random(175)
            people=[]
            for _ in range(128):
                person=[]
                for _ in range(4):
                    seq=list(schedules()["mixed"])
                    rng.shuffle(seq)
                    path=list(trajectory(seq*4,table,.15,rate))
                    person.append((path[300],path[1200]))
                people.append(person)
            for index,n in enumerate((100,400)):
                values=[x[index] for person in people for x in person]
                yield dict(curve=curve,mode=mode,rate=rate,rounds=n,mean=mean(values),sd=pstdev(values),
                           high=sum(min(x[index] for x in person)>=.9 for person in people),
                           at_one=values.count(1.),at_zero=values.count(0.))


def scale_check():
    """Treat the relative scale of positive feedback as an unknown, not a fit."""
    for curve, mode, scale in product(CURVES, MODES, (.25, .5, 1/1.8, 1.)):
        table = {}
        for key, case in CASES.items():
            pos, neg = effects(case, curve, mode)
            table[key] = pos*scale, neg
        for d, rate in product((0., .15, .9), (.001, .002, .003)):
            record = dict(curve=curve, mode=mode, scale=scale, start=d, rate=rate)
            for key, (pos, neg) in table.items():
                record["s_"+key] = pos-neg*(1-d)
            for name in ("mixed", "high", "failed"):
                path = list(trajectory(schedules()[name]*4, table, d, rate))
                record[name+"_100"] = path[300]
                record[name+"_400"] = path[1200]
            yield record


if __name__=="__main__":
    save("scale.csv", scale_check())
    for name,fn in (("cases",cases),("sensitivity",sensitivity),("careers",careers),("inflation",inflation)):
        save(name+".csv",fn())
