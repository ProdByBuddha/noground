import subprocess,json,base64,time,os,sys
env={k:v for k,v in os.environ.items() if not k.startswith(('CLAUDE','ANTHROPIC','OPENAI')) }
model=sys.argv[1]; extra=sys.argv[2:]
p=subprocess.Popen(['claude','-p','--model',model,'--input-format','stream-json','--output-format','stream-json','--include-partial-messages','--verbose','--tools','','--strict-mcp-config','--setting-sources','','--no-session-persistence','--system-prompt','You watch a screen. Reply with only: c followed by x,y of the requested thing on a 0-999 grid. No prose.']+extra,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=open('err.txt','w'),env=env,text=True)
img=base64.b64encode(open('s.jpg','rb').read()).decode()
for i in range(5):
    c=[{'type':'image','source':{'type':'base64','media_type':'image/jpeg','data':img}},{'type':'text','text':f'turn {i}: click the centre of the screen'}]
    t=time.time(); p.stdin.write(json.dumps({'type':'user','message':{'role':'user','content':c}})+'\n'); p.stdin.flush()
    first=None
    for l in p.stdout:
        d=json.loads(l)
        if d['type']=='system' and d.get('subtype')=='init' and i==0: print('init',d.get('model'),d.get('apiKeySource'),'tools',len(d.get('tools',[])))
        if d['type']=='stream_event' and d['event'].get('type')=='content_block_delta' and d['event']['delta'].get('type')=='text_delta' and first is None: first=time.time()-t
        if d['type']=='result':
            u=d.get('usage',{}); print(i,'first %.2f'%(first or -1),'total %.2f'%(time.time()-t),repr(d.get('result'))[:100],{k:u.get(k) for k in ('input_tokens','cache_read_input_tokens','cache_creation_input_tokens','output_tokens')}); break
p.stdin.close(); p.wait(10)
