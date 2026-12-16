from common import *; import random; random.seed(3)
big='\n'.join(f'{random.randint(0,999):03}{random.randint(0,999):03}' for _ in range(400))
s=Sess('You repeat text exactly as given, with nothing added.')
s.send('Repeat:\n123456'); r=s.collect(); print('warm first %.2f'%r['first'],flush=True)
# interrupt mid-stream
st={}
def od(ts,out):
    if 'sent' not in st and out.count('\n')>=20:
        st['sent']=time.time(); st['lines']=out.count('\n'); s.raw({'type':'control_request','request_id':'r1','request':{'subtype':'interrupt'}})
s.send('Repeat:\n'+big); r=s.collect(od)
print('interrupt: sent at line',st.get('lines'),'final lines',r['out'].count('\n'),'time from interrupt to last text %.3f, to result %.3f'%(r['last']+s.t0-st['sent'],r['end']-st['sent']),'subtype',r['sub'],'ctrl',getattr(s,'ctrl',None) and s.ctrl[1].get('response',{}).get('subtype'),'out_tokens',r['usage'].get('output_tokens'),flush=True)
t=s.send('Repeat:\n654321'); r=s.collect(); print('after interrupt: first %.2f out %r (from interrupt-sent %.2f)'%(r['first'],r['out'][:30],t+r['first']-st['sent']),flush=True)
# interrupt and immediately send next message (no wait for result)
st={}
def od2(ts,out):
    if 'sent' not in st and out.count('\n')>=20:
        st['sent']=time.time(); s.raw({'type':'control_request','request_id':'r2','request':{'subtype':'interrupt'}}); s.raw({'type':'user','message':{'role':'user','content':[{'type':'text','text':'Repeat:\n777888'}]}})
s.send('Repeat:\n'+big); r=s.collect(od2); print('turn A ended lines',r['out'].count('\n'),'%.3f after interrupt'%(r['end']-st['sent']),flush=True)
s.t0=st['sent']; r=s.collect(); print('queued msg: first token %.2f s after interrupt+send, out %r'%(r['first'] or -1,r['out'][:30]),flush=True)
# no interrupt: message sent mid-stream
st={}
def od3(ts,out):
    if 'sent' not in st and out.count('\n')>=20:
        st['sent']=time.time(); s.raw({'type':'user','message':{'role':'user','content':[{'type':'text','text':'Repeat:\n999000'}]}})
s.send('Repeat:\n'+'\n'.join(big.split('\n')[:150])); r=s.collect(od3); print('no-interrupt: turn A lines',r['out'].count('\n'),'ended %.2f after mid-send'%(r['end']-st['sent']),flush=True)
s.t0=st['sent']; r=s.collect(); print('no-interrupt queued msg first token %.2f after send, out %r'%(r['first'] or -1,r['out'][:30]),flush=True)
s.close()
