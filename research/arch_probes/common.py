import subprocess,json,time,os,base64,threading,queue
ENV={k:v for k,v in os.environ.items() if not k.startswith(('CLAUDE','ANTHROPIC','OPENAI'))}
HERE=os.path.dirname(os.path.abspath(__file__))
class Sess:
    def __init__(s,system,model='claude-sonnet-5-5',extra=('--effort','low')):
        s.p=subprocess.Popen(['claude','-p','--model',model,'--input-format','stream-json','--output-format','stream-json','--include-partial-messages','--verbose','--tools','','--strict-mcp-config','--setting-sources','','--no-session-persistence','--system-prompt',system,*extra],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=ENV,text=True,cwd=HERE)
        s.q=queue.Queue(); threading.Thread(target=s._rd,daemon=True).start()
    def _rd(s):
        for l in s.p.stdout:
            try: s.q.put((time.time(),json.loads(l)))
            except Exception: pass
        s.q.put((time.time(),None))
    def raw(s,d): s.p.stdin.write(json.dumps(d)+'\n'); s.p.stdin.flush()
    def send(s,text,img=None):
        c=[]
        if img: c.append({'type':'image','source':{'type':'base64','media_type':'image/jpeg','data':base64.b64encode(open(img,'rb').read()).decode()}})
        c.append({'type':'text','text':text}); s.t0=time.time(); s.raw({'type':'user','message':{'role':'user','content':c}}); return s.t0
    def collect(s,on_delta=None,timeout=120):
        first=None;last=None;out='';n=0
        while True:
            ts,d=s.q.get(timeout=timeout)
            if d is None: return dict(first=first,out=out,dead=True)
            if d['type']=='stream_event' and d['event'].get('type')=='content_block_delta' and 'text' in d['event']['delta']:
                if first is None: first=ts-s.t0
                last=ts-s.t0; out+=d['event']['delta']['text']; n+=1
                if on_delta: on_delta(ts,out)
            elif d['type']=='control_response': s.ctrl=(ts,d)
            elif d['type']=='result':
                return dict(first=first,last=last,total=ts-s.t0,out=out,chunks=n,usage=d.get('usage',{}),sub=d.get('subtype'),end=ts)
    def close(s):
        try: s.p.stdin.close(); s.p.wait(10)
        except Exception: pass
