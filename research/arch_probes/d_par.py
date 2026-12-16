from common import *
sysm='You watch a screen. Reply with only six digits xxxyyy (thousandths of width and height) for the requested thing. No prose.'
A=Sess(sysm);B=Sess(sysm)
for n,s in (('A',A),('B',B)):
    s.send('warm: centre of screen','overview0.jpg'); r=s.collect(); print(n,'warm first %.2f'%r['first'],flush=True)
for rnd in range(2):
    A.send('top-left corner','overview1.jpg'); time.sleep(0.4); B.send('bottom-right corner','overview2.jpg')
    out={}
    def run(n,s): out[n]=s.collect()
    ts=[threading.Thread(target=run,args=x) for x in (('A',A),('B',B))]; [t.start() for t in ts]; [t.join() for t in ts]
    print('round',rnd,'staggered 0.4s: A first %.2f total %.2f | B first %.2f total %.2f'%(out['A']['first'],out['A']['total'],out['B']['first'],out['B']['total']),flush=True)
A.close();B.close()
