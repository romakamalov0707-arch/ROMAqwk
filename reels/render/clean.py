import cv2,numpy as np,sys,subprocess
Y0,Y1=1400,1600
def vfill(band,m):
    """fill masked pixels per column by linear interpolation between rows above and below the mask"""
    out=band.astype(np.float32).copy()
    cols=np.nonzero(m.any(0))[0]
    if len(cols)==0: return band
    hgt=m.shape[0]
    rows=np.arange(hgt)
    mm=m[:,cols].astype(bool)
    y0=np.argmax(mm,0); y1=hgt-1-np.argmax(mm[::-1],0)
    a=np.clip(y0-3,0,hgt-1); b=np.clip(y1+3,0,hgt-1)
    # average a few rows for stability
    top=(out[np.clip(a-2,0,hgt-1),cols]+out[a,cols])/2
    bot=(out[np.clip(b+2,0,hgt-1),cols]+out[b,cols])/2
    t=np.clip((rows[:,None]-a[None,:])/np.maximum(b-a,1)[None,:],0,1)[...,None]
    fill=top[None]*(1-t)+bot[None]*t
    inside=((rows[:,None]>=a[None,:])&(rows[:,None]<=b[None,:]))[...,None]
    out[:,cols]=np.where(inside,fill,out[:,cols])
    return np.clip(out,0,255).astype(np.uint8)

def clean(f):
    band=f[Y0:Y1]
    g=cv2.cvtColor(band,cv2.COLOR_BGR2GRAY)
    hsv=cv2.cvtColor(band,cv2.COLOR_BGR2HSV)
    white=((g>185)&(hsv[...,1]<60)).astype(np.uint8)
    dark=(g<55).astype(np.uint8)
    core=white&cv2.dilate(dark,np.ones((9,9),np.uint8))
    # keep only components of reasonable glyph-band size
    n,lab,st,_=cv2.connectedComponentsWithStats(cv2.dilate(core,np.ones((5,25),np.uint8)))
    keep=np.zeros_like(core)
    for k in range(1,n):
        x,y,w,h,a=st[k]
        if a>150 and (h<110 or w>250): keep[lab==k]=1
    m=cv2.dilate(white&keep,np.ones((3,3),np.uint8))
    m=cv2.dilate(m,np.ones((17,17),np.uint8))&cv2.dilate(keep,np.ones((15,15),np.uint8))
    m=cv2.dilate(m,np.ones((5,5),np.uint8))
    if m.any():
        band2=vfill(band,m)
        # soften patch
        bl=cv2.GaussianBlur(band2,(0,0),3)
        mm=cv2.GaussianBlur(m.astype(np.float32),(0,0),4)[...,None]
        band2=(band2*(1-mm*0.6)+bl*(mm*0.6)).astype(np.uint8)
        f=f.copy();f[Y0:Y1]=band2
    return f,m
if __name__=='__main__':
    cap=cv2.VideoCapture('src.mov');outs=[]
    for t in [float(x) for x in sys.argv[1:]]:
        cap.set(cv2.CAP_PROP_POS_FRAMES,int(t*60));ok,f=cap.read()
        c,m=clean(f);outs.append(np.vstack([f[1380:1620],c[1380:1620]]))
    cv2.imwrite('frames/cleantest.png',cv2.resize(np.vstack(outs),None,fx=0.5,fy=0.5))
