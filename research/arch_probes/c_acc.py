from common import *; import random,re
from PIL import Image,ImageDraw,ImageFont
random.seed(11)
W,H=3072,1920  # native px of a 1536x960 pt display at 2x
F=ImageFont.load_default(size=26); F2=ImageFont.load_default(size=40)
def scene(i):
    im=Image.new('RGB',(W,H),(236,236,240)); d=ImageDraw.Draw(im)
    d.rectangle([0,0,W,56],fill=(210,210,216)); d.text((30,10),'File  Edit  View  Window  Help',fill=(20,20,20),font=F)
    for k in range(6): d.rectangle([200+k*460,300,200+k*460+380,1700],outline=(150,150,160),width=3)
    items={}; used=[]
    letters='ABCDEFGHJKLMNPQRSTUVWXYZ'
    while len(items)<28:
        x=random.randint(80,W-260); y=random.randint(120,H-120)
        if any(abs(x-a)<240 and abs(y-b)<70 for a,b in used): continue
        used.append((x,y)); lab=random.choice(letters)+random.choice(letters)+str(random.randint(2,9))
        if lab in items: continue
        d.rectangle([x,y,x+32,y+32],outline=(40,40,40),width=3,fill=(255,255,255)); d.text((x+44,y-1),lab,fill=(10,10,10),font=F)
        items[lab]=(x+16,y+16)
    return im,items
FW,FH=768,288
res={'overview':[],'composite':[]}
for mode in ('overview','composite'):
    sysm=('You see a screenshot. Reply with only six digits: xxxyyy, the centre of the requested checkbox square, x and y each 000-999 as thousandths of the image width and height. No other text.' if mode=='overview' else
     'You see one image with two panels. Top: the whole screen, shrunk. Bottom (below the red line): a sharp full-detail crop of part of the screen; a red box in the top panel shows where the crop is. Reply with only six digits: xxxyyy, the centre of the requested checkbox square, x and y each 000-999 as thousandths of the WHOLE image width and height. If the checkbox is visible in the bottom panel, point at it there, because it is sharper. No other text.')
    s=Sess(sysm)
    for i in range(5):
        im,items=scene(i); lab=sorted(items)[(i*5)%len(items)]; tx,ty=items[lab]
        ov=im.resize((768,480),Image.LANCZOS)
        if mode=='overview': img=ov; 
        else:
            infov=i<4  # last case: target outside the crop
            cx,cy=(tx+random.randint(-250,250),ty+random.randint(-90,90)) if infov else ((tx+1500)%W,(ty+800)%H)
            fx=min(max(cx-FW//2,0),W-FW); fy=min(max(cy-FH//2,0),H-FH)
            img=Image.new('RGB',(768,480+4+FH),(255,0,0)); d=ImageDraw.Draw(ov); d.rectangle([fx/4,fy/4,(fx+FW)/4,(fy+FH)/4],outline=(255,0,0),width=1)
            img.paste(ov,(0,0)); img.paste(im.crop((fx,fy,fx+FW,fy+FH)),(0,484))
        fn=f'{mode}{i}.jpg'; img.save(fn,quality=80)
        s.send(f'Checkbox {lab}',fn); r=s.collect(); m=re.search(r'(\d{3})(\d{3})',r['out'])
        if not m: print(mode,i,'bad',repr(r['out'])); continue
        u,v=int(m[1])/1000*img.width,int(m[2])/1000*img.height
        if mode=='overview' or v<480: px,py,panel=u*4,v*4,'top'
        else: px,py,panel=fx+u,fy+(v-484),'crop'
        err=((px-tx)**2+(py-ty)**2)**.5/2  # points
        us=r['usage']; res[mode].append(err)
        print(f"{mode} {i} {lab} panel={panel} err={err:.1f}pt hit16pt={abs(px-tx)<=16 and abs(py-ty)<=16} first {r['first']:.2f}s in={us.get('input_tokens')} cr={us.get('cache_read_input_tokens')} cc={us.get('cache_creation_input_tokens')} out={us.get('output_tokens')} raw={r['out'].strip()!r}",flush=True)
    s.close()
for k,v in res.items(): print(k,'median err pt',sorted(v)[len(v)//2] if v else None, 'all',[round(x,1) for x in v])
