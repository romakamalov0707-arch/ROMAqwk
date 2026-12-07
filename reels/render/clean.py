import cv2,numpy as np,sys,subprocess
Y0,Y1=1400,1600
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
        if a>150 and h<110: keep[lab==k]=1
    m=cv2.dilate(white&keep,np.ones((3,3),np.uint8))
    m=cv2.dilate(m,np.ones((17,17),np.uint8))&cv2.dilate(keep,np.ones((15,15),np.uint8))
    m=cv2.dilate(m,np.ones((5,5),np.uint8))
    if m.any():
        band2=cv2.inpaint(band,m*255,7,cv2.INPAINT_TELEA)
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
