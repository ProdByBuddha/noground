"""Scores camera runs: score.py RUN_DIR... (prints one line per run and a total)."""
import json, sys, re
CANON = ["double click", "click", "throw up", "throw down", "throw left", "throw right", "open twice", "zoom in", "zoom out", "grab"]
CLS = {3: "click", 4: "click", 5: "throw up", 6: "throw down", 7: "throw left", 8: "throw right", 9: "open twice", 10: "double click", 11: "double click", 12: "zoom in", 13: "zoom out", 14: "grab"}
FAM = {"double click": "click", "throw right": "throw left"}
fam = lambda n: FAM.get(n, n)
WIN = 2.5
def canon(s):
    s = re.sub(r"[^a-z ]", " ", s.lower()); s = " ".join(s.split())
    for c in CANON:
        if c in s: return c
    return None
def score(run):
    r = json.load(open(f"{run}/result.json"))
    try: off = float(open(f"{run}/camstart").read()) - r.get("t0", 0)
    except Exception: off = r.get("offset", 1.0)
    ev = [(CLS[c], a, b) for c, a, b in r["events"]]
    said = [(t - off, canon(s)) for t, s, _ in r["said"]]
    secs = r["secs"]; said = [x for x in said if 6 < x[0] < secs]   # same window the labels use, roughly
    ev = [e for e in ev]
    def match(strict):
        used, hits, delays = set(), 0, []
        for n, a, b in ev:
            for j, (t, s) in enumerate(said):
                if j in used or s is None or not (a <= t <= b + WIN): continue
                if (s == n) if strict else (fam(s) == fam(n)): used.add(j); hits += 1; delays.append(t - b); break
        return hits, delays, used
    hs, ds, _ = match(True); hf, df, used = match(False)
    fa = len(said) - len(used)
    s = r.get("summary", {}); inp, cached, out, turns = s.get("input", 0), s.get("cached", 0), s.get("output", 0), s.get("turns", 0)
    cost = inp * 2.5e-6 + cached * 0.1e-6 + out * 10e-6
    mins = r["secs"] / 60
    return dict(run=run.split("/")[-1], n=len(ev), strict=hs, family=hf, fa=fa, fa_min=fa / mins, said=len(said), delay=sorted(df)[len(df) // 2] if df else None, delays=df, looks_min=turns / mins, cost=cost, off=round(off, 2), mins=mins)
if __name__ != "__main__": sys.argv = sys.argv[:1]
rows = [score(r.rstrip("/")) for r in sys.argv[1:]]
for x in rows: print(json.dumps({k: (round(v, 2) if isinstance(v, float) else v) for k, v in x.items() if k != "delays"}))
if len(rows) > 1:
    N = sum(x["n"] for x in rows); M = sum(x["mins"] for x in rows); D = sorted(d for x in rows for d in x["delays"])
    print(f"TOTAL gestures {N} strict {sum(x['strict'] for x in rows)} ({100*sum(x['strict'] for x in rows)/N:.0f}%) family {sum(x['family'] for x in rows)} ({100*sum(x['family'] for x in rows)/N:.0f}%) "
          f"false/min {sum(x['fa'] for x in rows)/M:.2f} looks/min {sum(x['looks_min']*x['mins'] for x in rows)/M:.0f} cost/min ${sum(x['cost'] for x in rows)/M:.3f} delay median {D[len(D)//2]:.2f} s, 90% {D[len(D)*9//10]:.2f} s")
