"""How often Jev answers a question about dates correctly, by kind of question.

Twelve kinds, thirty of each, with the dates drawn from a fixed seed and the
answer computed here. Half of each yes/no kind should be a yes. An answer counts
as right when the probability on the correct side is over 0.5, or when a Choice
picks the correct label.

    python3 corpus/dates.py [--env=.env] [--model=jev-1.16.0]
"""
import os, pathlib, random, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from answers import ask, key

arg = lambda name, default: next((a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith(f'--{name}=')), default)

R=random.Random(90210); C=[]
L=lambda d:f'{d:%B} {d.day}, {d.year}'; D=lambda d:f'{d.day} {d:%B} {d.year}'; I=lambda d:d.isoformat(); X=lambda d:f'{d:%d/%m/%Y}'
def rd(a=date(2025,1,1),n=900): return a+timedelta(days=R.randrange(n))
def add(f,state,q,truth,gap=None,crit=None): C.append(dict(f=f,state=state,q=q,truth=truth,gap=gap,crit=crit))
def addm(d,m):
    y,mm=divmod(d.month-1+m,12); return date(d.year+y,mm+1,d.day)
def bus(d,n):
    while n:
        d+=timedelta(days=1); n-=d.weekday()<5
    return d
for i in range(30):
    ok=i%2==0
    w=R.choice([14,21,30,45,60,90]); d=rd(); g=R.randint(1,3)
    e=d+timedelta(days=w-g if ok else w+g)
    add('window, 1-3 days off the limit',{'policy':f'A claim must be filed within {w} days of the delivery date.','case':f'The parcel was delivered on {L(d)}. The claim was filed on {L(e)}.'},'Was the claim filed in time?',ok,g)
    d=rd(); e=d+timedelta(days=w if ok else w+1)
    add('window, exactly on the limit',{'policy':f'A claim must be filed within {w} days of the delivery date. Day {w} after delivery still counts.','case':f'The parcel was delivered on {L(d)}. The claim was filed on {L(e)}.'},'Was the claim filed in time?',ok,0)
    d=rd(); g=R.randint(1,6); e=d+timedelta(days=w-g if ok else w+g); a,b=R.choice([(I,D),(X,L),(D,X),(L,I)])
    add('window, mixed formats',{'policy':f'A claim must be filed within {w} days of the delivery date. Dates with slashes are day/month/year.','case':f'Delivered: {a(d)}. Claim filed: {b(e)}.'},'Was the claim filed in time?',ok,g)
    d=rd(); g=R.randint(1,12); e=d+timedelta(days=g if ok else -g); a,b=R.choice([(I,X),(X,D),(L,X),(D,I)])
    add('order, mixed formats',{'note':'Dates with slashes are day/month/year.','renewed':a(d),'incident_started':b(e)},'Did the subscription renew before the incident started?',ok,g)
    t=rd(); g=R.randint(1,4); ago=R.choice([2,3,4,5]); lim=ago*7+(R.randint(1,4) if ok else -R.randint(1,4)); wd=t-timedelta(weeks=ago)
    add('relative dates',{'today':f'{t:%A} {D(t)}','policy':f'Returns are accepted up to {lim} days after purchase.','message':f'I bought this {["","","two","three","four","five"][ago]} weeks ago today and want to send it back.'},'Is the return still allowed today?',ok,abs(lim-ago*7))
    s=R.choice([2,4,7,10]); q=R.randint(1,4); fy=2026; start=date(fy,s,1); qs=addm(start,3*(q-1)); qe=addm(start,3*q)
    e=qs+timedelta(days=R.randrange((qe-qs).days)) if ok else R.choice([qs-timedelta(days=R.randint(1,20)),qe+timedelta(days=R.randint(0,19))])
    add('fiscal quarters',{'rule':f'The fiscal year starts on {start:%B} 1 and is split into four quarters of three months.','invoice':f'Issued {D(e)}.','fiscal_year':f'The one starting {D(start)}'},f'Was the invoice issued in the {["first","second","third","fourth"][q-1]} quarter of that fiscal year?',ok)
    n=R.choice([3,5,7,10]); d=rd()
    while d.weekday()>4: d+=timedelta(days=1)
    e=bus(d,n) if ok else bus(d,n+1)
    if ok and R.random()<.5: e=bus(d,n-1)
    add('business days',{'policy':f'A refund must be paid within {n} business days of approval. Saturdays and Sundays are not business days and there are no public holidays. The approval day is day 0.','case':f'Approved on {d:%A} {D(d)}. Paid on {e:%A} {D(e)}.'},'Was the refund paid in time?',ok)
    z,nm=R.choice([('America/New_York','New York'),('Asia/Tokyo','Tokyo'),('Asia/Kolkata','Mumbai')]); d=rd(); dl=datetime(d.year,d.month,d.day,17,0,tzinfo=ZoneInfo(z)); g=R.choice([20,45,90,150])
    e=(dl+timedelta(minutes=-g if ok else g)).astimezone(timezone.utc); off=dl.strftime('%z'); 
    add('time zones',{'deadline':f'{D(d)}, 17:00 {nm} time (UTC{off[:3]}:{off[3:]})','submitted':f'{e.day} {e:%B} {e.year}, {e:%H:%M} UTC'},'Was the bid submitted before the deadline?',ok,g)
    m=R.choice([3,6,9,18]); d=rd().replace(day=R.randint(5,24)); g=R.randint(1,4); e=addm(d,m)+timedelta(days=-g if ok else g)
    add('months',{'policy':f'The warranty lasts {m} months from purchase.','case':f'Bought on {L(d)}. The fault was reported on {L(e)}.'},'Was the fault reported while the warranty was running?',ok,g)
    ds=R.sample(range(40),3); b=rd(); ds=[b+timedelta(days=x) for x in ds]; fs=R.sample([I,D,X,L],3); ks=['quote_a','quote_b','quote_c']
    add('earliest of three',{'note':'Dates with slashes are day/month/year.',**{k:f'expires {f(x)}' for k,f,x in zip(ks,fs,ds)}},'Which quote expires first?',ks[ds.index(min(ds))],crit={k:f'`{k}` expires first' for k in ks})
    d=rd(); g=R.randint(1,6); e=d+timedelta(days=w-g if ok else w+g); s0=d-timedelta(days=R.randint(3,9)); z0=e+timedelta(days=R.randint(5,30)) 
    add('window among other dates',{'policy':f'A claim must be filed within {w} days of the delivery date.','log':f'Ordered {D(s0)}. Dispatched {D(s0+timedelta(days=1))}. Delivered {D(d)}. Claim filed {D(e)}. Claim assigned to an agent {D(z0)}.'},'Was the claim filed in time?',ok,g)
    d=rd(); e=d+timedelta(days=R.randint(1,5) if ok else R.randint(150,400))
    add('months apart (easy)',{'policy':'A claim must be filed within 30 days of the delivery date.','case':f'The parcel was delivered on {L(d)}. The claim was filed on {L(e)}.'},'Was the claim filed in time?',ok)


def right(case):
    question = {'type': 'choice' if case['crit'] else 'noul', 'instructions': case['q']}

    if case['crit']:
        question['criteria'] = case['crit']

    answer = ask(api_key, case['state'], 'q', question)

    return answer['choice'] == case['truth'] if case['crit'] else (answer['noul'] > 0.5) == case['truth']


if __name__ == '__main__':
    api_key = key(arg('env', '.env' if pathlib.Path('.env').is_file() else None))
    os.environ['TYPESAFE_DEFAULT_MODEL'] = model = arg('model', os.environ.get('TYPESAFE_DEFAULT_MODEL') or 'jev-latest')

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(right, C))

    print(f'asked of {model}\n')

    for kind in dict.fromkeys(case['f'] for case in C):
        got = [ok for case, ok in zip(C, results) if case['f'] == kind]
        print(f'{kind:32s}{sum(got):4d}/{len(got)}')

    print(f'{"all":32s}{sum(results):4d}/{len(results)}')
