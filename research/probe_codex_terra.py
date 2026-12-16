import os,subprocess,json,base64,time,sys
img='data:image/jpeg;base64,'+base64.b64encode(open('s.jpg','rb').read()).decode()
cmd="export PATH=$HOME/.local/bin:$PATH; mkdir -p /tmp/ng; cd /tmp/ng; exec env -u OPENAI_API_KEY codex app-server -c mcp_servers={} -c web_search='\"disabled\"' 2>/tmp/ng/err"
p=subprocess.Popen(['ssh','-T','-o','BatchMode=yes',os.environ['CODEX_HOST'],cmd],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
n=0
def send(m,par,notify=False):
    global n
    d={'method':m,'params':par}
    if not notify: n+=1; d['id']=n
    p.stdin.write(json.dumps(d)+'\n'); p.stdin.flush(); return n
def wait(i):
    for l in p.stdout:
        d=json.loads(l)
        if d.get('id')==i: return d
r=wait(send('initialize',{'clientInfo':{'name':'noground','version':'0'}})); send('initialized',{},True)
r=wait(send('account/read',{})); print('auth',(r.get('result',{}).get('account') or {}).get('type'))
r=wait(send('model/list',{})); 
for m in r.get('result',{}).get('data',[]):
    if 'terra' in m['id']: print({k:m.get(k) for k in ('id','supportedReasoningEfforts','serviceTiers','inputModalities')})
for tier in (None,'priority'):
    par={'model':'gpt-6.1-terra','ephemeral':True,'cwd':'/tmp/ng','sandbox':'read-only','approvalPolicy':'never','baseInstructions':'You watch a screen. Reply with only: c followed by x,y of the requested thing on a 0-999 grid. No prose, no tools.'}
    if tier: par['serviceTier']=tier
    r=wait(send('thread/start',par)); 
    if 'error' in r: print(r['error']); continue
    tid=r['result']['thread']['id']
    for i in range(4):
        t=time.time(); send('turn/start',{'threadId':tid,'effort':'low','input':[{'type':'image','url':img},{'type':'text','text':f'turn {i}: click the centre of the screen'}]})
        first=None; txt='';u=None
        for l in p.stdout:
            d=json.loads(l); m=d.get('method','')
            if 'error' in d: print(d['error']); break
            if m=='item/agentMessage/delta':
                first=first or time.time()-t; txt+=d['params']['delta']
            if m=='thread/tokenUsage/updated': u=d['params']['tokenUsage']['last']
            if m=='error': print(json.dumps(d)[:300])
            if m=='turn/completed': break
        print(tier,i,'first %.2f total %.2f'%(first or -1,time.time()-t),repr(txt)[:80],u)
p.stdin.close(); p.wait(10)
