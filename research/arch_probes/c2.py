from common import *; import random,re,sys
from PIL import Image,ImageDraw,ImageFont
exec(open('c_acc.py').read().split("FW,FH=768,288")[0].split("from PIL import Image,ImageDraw,ImageFont")[1])
FW,FH=768,288
# 1) offline re-score of the first composite run (parser bug: took first digit run, model's final answer was the last)
raws={1:'624716',2:'456802',3:'479887',4:'569374'}; pix={1:'479553',2:'350619',3:'368685',4:'437289'}
random.seed(11)
for i in range(5): scene(i)   # overview pass consumed scenes only
geo=[]
for i in range(5):
    im,items=scene(i); lab=sorted(items)[(i*5)%len(items)]; tx,ty=items[lab]; infov=i<4
    cx,cy=(tx+random.randint(-250,250),ty+random.randint(-90,90)) if infov else ((tx+1500)%W,(ty+800)%H)
    fx=min(max(cx-FW//2,0),W-FW); fy=min(max(cy-FH//2,0),H-FH); geo.append((im,items,lab,tx,ty,fx,fy))
def score(u,v,g):
    im,items,lab,tx,ty,fx,fy=g
    if v<480: px,py,p=u*4,v*4,'top'
    elif v>=484: px,py,p=fx+u,fy+(v-484),'crop'
    else: return 'gutter',9999
    return p,((px-tx)**2+(py-ty)**2)**.5/2
for i in raws:
    a=raws[i]; b=pix[i]
    print('rescore',i,'thousandths',score(int(a[:3])/1000*768,int(a[3:])/1000*772,geo[i]),'pixels',score(int(b[:3]),int(b[3:]),geo[i]))
if len(sys.argv)>1:
    random.seed(23)
    sysm='You see one 768x772 image with two panels. Top (rows 0-479): the whole screen, shrunk. Bottom (rows 484-771): a sharp full-detail crop of part of the screen; the red box in the top panel shows where the crop is. Reply with exactly six digits and nothing else: xxxyyy = the pixel column (000-767) and pixel row (000-771) in this image of the centre of the requested checkbox square. If the checkbox is visible in the bottom panel, point at it there. No words, no working.'
    s=Sess(sysm)
    for i in range(6):
        im,items=scene(i); lab=sorted(items)[(i*7+3)%len(items)]; tx,ty=items[lab]; infov=i not in (2,5)
        cx,cy=(tx+random.randint(-250,250),ty+random.randint(-90,90)) if infov else ((tx+1500)%W,(ty+800)%H)
        fx=min(max(cx-FW//2,0),W-FW); fy=min(max(cy-FH//2,0),H-FH)
        ov=im.resize((768,480),Image.LANCZOS); img=Image.new('RGB',(768,772),(255,0,0)); d=ImageDraw.Draw(ov); d.rectangle([fx/4,fy/4,(fx+FW)/4,(fy+FH)/4],outline=(255,0,0),width=1)
        img.paste(ov,(0,0)); img.paste(im.crop((fx,fy,fx+FW,fy+FH)),(0,484)); fn=f'px{i}.jpg'; img.save(fn,quality=80)
        s.send(f'Checkbox {lab}',fn); r=s.collect(); m=re.findall(r'\d{6}',r['out'])
        p,e=score(int(m[-1][:3]),int(m[-1][3:]),(im,items,lab,tx,ty,fx,fy)) if m else ('bad',9999)
        us=r['usage']; print(f"pixel-composite {i} {lab} incrop={infov} panel={p} err={e:.1f}pt hit={e<=8} first {r['first']:.2f}s cc={us.get('cache_creation_input_tokens')} out={us.get('output_tokens')} raw={r['out'].strip()!r}",flush=True)
    s.close()
