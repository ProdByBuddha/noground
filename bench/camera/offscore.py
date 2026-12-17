"""Scores offline answers: offscore.py NAME ANSWERS.json  (a say counts if its picture was made within 1.5 s after the gesture ended)."""
import json, sys, re
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
name, f = sys.argv[1:3]
from score import canon, fam, CLS
ev = [tuple(int(x) for x in l.split(",")) for l in open(f"/var/tmp/noground/hands/ann/temporal_annotations/{name}.txt") if l.strip()]
ev = [(CLS[c], (a - 1) / 30, b / 30) for c, a, b in ev if c in CLS]
res = json.load(open(f)); t0, t1 = min(r[0] for r in res), max(r[0] for r in res)
ev = [e for e in ev if t0 + 1 < e[2] < t1 - 1.5]
said = [(t, canon(m.group(1))) for t, txt, _ in res for m in [re.search(r"say (.*)", txt)] if m]
used = set(); hs = hf = 0; rows = []
for n, a, b in ev:
    got = [(j, s) for j, (t, s) in enumerate(said) if j not in used and b - 0.2 <= t <= b + 1.5 + 0.8]
    rows.append((round(a, 1), round(b, 1), n, [s for _, s in got]))
    for j, s in got:
        if fam(s) == fam(n): used.add(j); hf += 1; hs += s == n; break
cost = sum(u.get("input_tokens", 0) * 2.5e-6 + u.get("cache_creation_input_tokens", 0) * 2.5e-6 + u.get("cache_read_input_tokens", 0) * 0.1e-6 + u.get("output_tokens", 0) * 10e-6 for _, _, u in res)
print(f"{name}: gestures {len(ev)} strict {hs} family {hf}; says {len(said)} unmatched {len(said) - len(used)}; pictures {len(res)} over {t1 - t0:.0f}s; cost ${cost:.3f}")
for r in rows: print("  ", r)
