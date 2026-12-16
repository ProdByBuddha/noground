import subprocess,json,time,os,sys
env={k:v for k,v in os.environ.items() if not k.startswith(('CLAUDE','ANTHROPIC','OPENAI')) }
def sess(model,extra):
    return subprocess.Popen(['claude','-p','--model',model,'--input-format','stream-json','--output-format','stream-json','--include-partial-messages','--verbose','--tools','','--strict-mcp-config','--setting-sources','','--no-session-persistence','--system-prompt','You repeat text exactly as given, with nothing added.']+extra,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=env,text=True,cwd='.')
import random; random.seed(4)
pts=[(random.randint(0,999),random.randint(0,999)) for _ in range(40)]
enc={'glyph ⌖xxx,yyy⎆':''.join(f'⌖{x:03},{y:03}⎆' for x,y in pts),
'ascii c x,y newline':'\n'.join(f'c {x},{y}' for x,y in pts),
'ascii x y newline':'\n'.join(f'{x} {y}' for x,y in pts),
'packed 6 digits newline':'\n'.join(f'{x:03}{y:03}' for x,y in pts),
'semicolon x,y;':''.join(f'{x},{y};' for x,y in pts),
'grid cells a1':' '.join(f'{chr(97+x%26)}{y%40}' for x,y in pts)}
for model,ex in (('claude-sonnet-5-5',['--effort','low']),):
    p=sess(model,ex)
    for name,s in enc.items():
        t=time.time(); p.stdin.write(json.dumps({'type':'user','message':{'role':'user','content':'Repeat:\n'+s}})+'\n'); p.stdin.flush(); ts=[];out=''
        for l in p.stdout:
            d=json.loads(l)
            if d['type']=='stream_event' and d['event'].get('type')=='content_block_delta' and 'text' in d['event']['delta']: ts.append(time.time()-t); out+=d['event']['delta']['text']
            if d['type']=='result':
                n=d['usage']['output_tokens']; g=ts[-1]-ts[0]
                print(f"{model} {name:26} tok/click {n/40:.2f} exact={out.strip()==s} first {ts[0]:.2f}s stream {g:.2f}s => {40/max(g,.001):.0f} clicks/s, {n/max(g,.001):.0f} tok/s, chunks {len(ts)}"); break
    p.stdin.close(); p.wait(10)
