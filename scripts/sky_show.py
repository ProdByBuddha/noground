"""Prints what happened in a run: what was said, what Claude wrote, what noground asked. scripts/sky_show.py RUN_FOLDER"""
import json, pathlib, subprocess, sys
d = pathlib.Path(sys.argv[1]); R = lambda f: [json.loads(l) for l in open(d/f)] if (d/f).exists() else []
v0 = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=start_time', '-of', 'csv=p=0', str(d/'video.mkv')], capture_output=True, text=True).stdout)
ov = R('overlay.jsonl'); lg = R('log.jsonl'); off = next(o['t'] for o in ov if o['v'].get('hud', {}).get('turns') == 1) - next(l['t'] for l in lg if 'send' in l['e'])
ev = [(s['t'], f"SAID   ({s['secs']:.1f}s) #{i}") for i, s in enumerate(R('mic/said.jsonl'))] + [(p['t'], 'PAGE   ' + p['v']) for p in R('page.jsonl') if 'key-' not in p['v']]
ev += [(o['t'], 'SHOW   ' + json.dumps(o['v'])[:260]) for o in ov if not {'hud', 'eye', 'tap', 'ready', 'fired'} & set(o['v'])]
b = ''; bt = 0
for l in lg + [{'e': {}, 't': 0}]:
    e = l['e']
    if 'delta' in e: bt = bt or l['t']; b += e['delta']; continue
    if b.strip() in ('w', ''): b = ''; bt = 0 # only waiting
    if b: ev.append((bt + off, 'MODEL  ' + repr(b)[:700])); b = ''; bt = 0
    if 'summary' in e: ev.append((l['t'] + off, 'SUM    ' + json.dumps({k: x for k, x in e['summary'].items() if k not in ('first_token_ms',)})[:300]))
for t, s in sorted(ev): print(f'{t/1000 - v0:7.2f}', s)
