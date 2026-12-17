"""What each benchmark run would cost at API prices. usage: cost.py RESULTS.jsonl (the file run.py appends to)"""
import json,statistics as S,sys
R=[json.loads(l) for l in open(sys.argv[1])]
# USD per token, standard API tier, short context (official pages, Dec 17 2026)
T=dict(inp=1.00e-6,write=1.25e-6,cache=0.05e-6,out=5e-6)        # GPT-6.1 Terra
C=dict(inp=2.00e-6,write=2.50e-6,cache=0.10e-6,out=10e-6)       # Claude Sonnet 5.5
def cost(r,hi=False):
    a=r['agent']
    if 'claude' in a:
        o=r['own']; return o['input']*C['write']+o['cached']*C['cache']+o['output']*C['out']   # input here includes cache writes; priced all as writes (upper bound)
    t=r['tokens']; out=t['outputTokens']; cached=t['cachedInputTokens']; unc=t['inputTokens']-cached
    e0,e1=r['cut_off_estimate']; unc+=e1; cached+=e0-e1          # a cut-off reply counted as one more request the size of the last
    p=T['write'] if hi else T['inp']; return unc*p+cached*T['cache']+out*T['out']
for m in('jump','moving','grid','form','wait'):
    for a in('freefall','noground','noground-claude'):
        X=[r for r in R if r['mode']==m and r['agent']==a]
        if not X: continue
        c=[cost(r) for r in X]; h=[cost(r,True) for r in X]; H=sum(r['page'].get('hits',0) or 0 for r in X)
        print(f"{m:6} {a:16} n {len(X)} mean ${S.mean(c):.4f} (hi ${S.mean(h):.4f}) runs {[round(x,4) for x in c]} per hit {('$%.5f'%(sum(c)/H)) if H and m in('jump','moving') else '-'} per 100 hits {('$%.3f'%(100*sum(c)/H)) if H and m in('jump','moving') else '-'}")
