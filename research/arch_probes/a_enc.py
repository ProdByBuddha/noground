from common import *; import random; random.seed(7)
pts=[(random.randint(0,999),random.randint(0,999)) for _ in range(40)]
p2=[(random.randint(0,999),random.randint(0,999)) for _ in range(40)]
keys=['cmd+s','enter','cmd+shift+4','tab','esc','ctrl+a','down*5','cmd+z','alt+tab','backspace*3']
enc={'packed nl':'\n'.join(f'{x:03}{y:03}' for x,y in pts),
'packed space-sep':' '.join(f'{x:03}{y:03}' for x,y in pts),
'packed no-sep':''.join(f'{x:03}{y:03}' for x,y in pts),
'prefix r123456':'\n'.join(f'r{x:03}{y:03}' for x,y in pts),
'suffix 123456r':'\n'.join(f'{x:03}{y:03}r' for x,y in pts),
'prefix-sp r 123456':'\n'.join(f'r {x:03}{y:03}' for x,y in pts),
'drag g123456654321':'\n'.join(f'g{x:03}{y:03}{a:03}{b:03}' for (x,y),(a,b) in zip(pts,p2)),
'drag 123456 654321':'\n'.join(f'{x:03}{y:03} {a:03}{b:03}' for (x,y),(a,b) in zip(pts,p2)),
'scroll s123456-3':'\n'.join(f's{x:03}{y:03}-{1+i%9}' for i,(x,y) in enumerate(pts)),
'keys k cmd+s':'\n'.join('k '+keys[i%10] for i in range(40)),
}
s=Sess('You repeat text exactly as given, with nothing added.')
for name,t in enc.items():
    s.send('Repeat:\n'+t); r=s.collect(); n=r['usage']['output_tokens']; g=r['last']-r['first']
    print(f"{name:22} tok/action {n/40:.2f} exact={r['out'].strip()==t} first {r['first']:.2f}s stream {g:.2f}s => {40/max(g,.001):.0f}/s chunks {r['chunks']}",flush=True)
s.close()
