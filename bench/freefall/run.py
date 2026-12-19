"""One scored run. ffbench.py AGENT MODE SEED [LABEL] [-- extra options]. Same page, words, model and token counter for both agents."""
import glob,http.server,json,os,pathlib,subprocess,sys,tempfile,threading,time
HERE=pathlib.Path(__file__).resolve().parent; NG=HERE.parent.parent; ME=os.environ['HOME']
B=pathlib.Path(os.environ['FF_BENCH'])  # a folder of your own: freefall/ (its source, built), venv/ (its brain), home/.local/bin/codex (the counter in this folder), wire/, runs/
extra=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []; av=sys.argv[1:sys.argv.index('--')] if '--' in sys.argv else sys.argv[1:]
agent,mode,seed=av[0],av[1],int(av[2]); label=av[3] if len(av)>3 else agent
MODEL=os.environ.get('M','gpt-6.1-terra')
TASK={'moving':'An orange circle drifts around the dark area and jumps somewhere else each time it is clicked. Click it as many times as you can. Never finish; keep going until you are stopped.',
'jump':'An orange circle jumps somewhere else each time it is clicked. Click it as many times as you can. Never finish; keep going until you are stopped.',
'grid':'Click every orange circle exactly once. Finish when none are left.',
'form':'Fill in this form, then click Continue: event name Winter Meetup, city Duluth, Thursday, 45 guests, a workshop, parking needed, no outdoor seating. Finish when it says the event was created.',
'wait':'An export is running. When the Open file button appears, click it at once. Do not click anything before that. Finish after you have clicked it.'}[mode]
if agent=='noground' and mode in('moving','jump'): TASK+=' Do not use hit.'
secs={'moving':30,'jump':30,'grid':90,'form':90,'wait':60}[mode]; limit={'moving':75,'jump':75,'grid':120,'form':120,'wait':110}[mode]
page={'form':HERE/'form.html','wait':HERE/'wait.html'}.get(mode,NG/'bench/arena.html')
got={};done=threading.Event();first=[None]
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s): s.send_response(200); s.send_header('Content-Type','text/html'); s.end_headers(); s.wfile.write(page.read_bytes())
    def do_POST(s): got.update(json.loads(s.rfile.read(int(s.headers['Content-Length'])))); got['at']=time.time(); s.send_response(204); s.end_headers(); done.set()
    def log_message(*_): pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{srv.server_port}/?mode={mode}&secs={secs}&size=64&n=40&speed=120&seed={seed}&delay=45&post=/result'
run=B/'runs'/f"{time.strftime('%m%d-%H%M%S')}-{label}-{mode}"; run.mkdir(parents=True)
keep={k:v for k,v in os.environ.items() if k in('USER','LOGNAME','SHELL','LANG','TERM','XDG_RUNTIME_DIR','DBUS_SESSION_BUS_ADDRESS')}
env=keep|{'DISPLAY':':77','HOME':str(B/'home'),'CODEX_HOME':f'{ME}/.codex','FF_BENCH':str(B),'PATH':f"{B}/home/.local/bin:/usr/local/bin:/usr/bin:/bin",'FREEFALL_BENCH_DRIVE':'1'}
if '--backend' in extra and extra[extra.index('--backend')+1]=='claude': env['HOME']=ME; env['PATH']=f'{ME}/.local/bin:'+env['PATH']
tmp=tempfile.mkdtemp(prefix='ngbench'); mine=[]
def go(c,n,**k): p=subprocess.Popen(c,stdin=subprocess.DEVNULL,stdout=open(run/(n+'.out'),'w'),stderr=open(run/(n+'.err'),'w'),**k); mine.append(p); return p
br=go(['/opt/google/chrome/chrome','--ozone-platform=x11','--disable-gpu',f'--app={url}',f'--user-data-dir={tmp}','--no-first-run','--disable-background-timer-throttling','--no-default-browser-check','--window-position=0,0','--window-size=1600,900'],'chrome',env=keep|{'DISPLAY':':77','HOME':ME,'PATH':'/usr/bin:/bin'})
before=set(glob.glob(f'{B}/wire/*'))
if agent=='freefall':
    port=18765
    (B/'home/.config/freefall/config.toml').write_text('drive_allowed = true\nmax_turns = 400\nmax_seconds = 600\nlog_sessions = true\nconfirmations = false\n')
    brain=go([str(B/'venv/bin/freefall'),'serve','--port',str(port),'--provider',f'chatgpt:{MODEL}','--decider','local','--runs-dir',str(run/'ff')],'brain',env=env,cwd=B/'home')
time.sleep(5)  # the page, and Freefall's brain, are up before the clock starts
t0=time.time()
if agent=='freefall': a=go([str(B/'freefall/clients/target/release/freefall-linux'),'--brain',f'ws://127.0.0.1:{port}/v1/session','--mode','drive','--yes','--seconds',str(limit),'--text',TASK],'agent',env=env,cwd=B/'home')
else: a=go([str(NG/'target/release/noground'),'run',TASK,'--apps','Google-chrome','--log',str(run/'log.jsonl')]+(extra or ['--backend','codex','--model',MODEL]),'agent',env=env,cwd=B/'home')
while time.time()-t0<limit and not done.is_set() and a.poll() is None: time.sleep(.05)
end=time.time(); early=a.poll()
if mode in('grid','form','wait') and done.is_set():  # let it notice that it has finished, up to 15 s; those tokens count too
    while time.time()-end<15 and a.poll() is None: time.sleep(.1)
stop=time.time()
for p in reversed(mine):
    if p.poll() is None: p.send_signal(2)
for p in mine:
    try: p.wait(8)
    except subprocess.TimeoutExpired: p.terminate(); p.wait(8)
time.sleep(.5)
got.pop('events',None); th={};turns=0;comp={};images=0;models=set();err=[];acct=None;last={}
for f in set(glob.glob(f'{B}/wire/*'))-before:
    for l in open(f):
        o=json.loads(l)
        if o['t']>stop+1 and o['m']!='thread/tokenUsage/updated': continue
        if o['m']=='turn/start': turns+=1; images+=o['images']
        if o.get('u'): th[(f,o['th'])]=o['u']['total']
        if o['m']=='turn/completed': comp[o['status']]=comp.get(o['status'],0)+1
        if o.get('got'): models.add(json.dumps(o['got']))
        if o['m']=='error': err.append(o['e'])
        acct=o.get('account') or acct
# Codex reports nothing for a reply that was cut off: count each of those as one more request the size of the last one it did report
est=[0,0];cut=0;last=None
for f in sorted(set(glob.glob(f'{B}/wire/*'))-before):
    open_=False;seen={}
    for l in open(f):
        o=json.loads(l)
        if o['m']=='turn/start' and o['t']<=stop+1:
            if open_: cut+=1; est[0]+=last[0] if last else 0; est[1]+=last[1] if last else 0
            open_=True
        if o.get('u') and o['u']['total']['inputTokens']>seen.get(o['th'],0):
            seen[o['th']]=o['u']['total']['inputTokens']; u=o['u']['last']; last=(u['inputTokens'],u['inputTokens']-u['cachedInputTokens']); open_=False
    if open_: cut+=1; est[0]+=last[0] if last else 0; est[1]+=last[1] if last else 0
T={k:sum(u.get(k,0) for u in th.values()) for k in('inputTokens','cachedInputTokens','outputTokens','reasoningOutputTokens')}
res={'agent':label,'mode':mode,'seed':seed,'page':got,'wall_s':round((got.get('at') or end)-t0,1),'exited_early':early,'self_stop_s':round(stop-end,1),'turns':turns,'ended':comp,'images':images,'tokens':T,'total':T['inputTokens']+T['outputTokens'],'uncached':T['inputTokens']-T['cachedInputTokens']+T['outputTokens'],'cut_off':cut,'cut_off_estimate':est,'model':sorted(models),'account':acct,'errors':err[:2],'run':run.name}
if agent=='noground' and (run/'log.jsonl').exists():
    s=next((json.loads(l)['e']['summary'] for l in open(run/'log.jsonl') if '"summary"' in l),{}); s.pop('first_token_ms',None); res['own']=s
(run/'result.json').write_text(json.dumps(res,indent=1)); open(B/'results.jsonl','a').write(json.dumps(res)+'\n'); print(json.dumps(res))
