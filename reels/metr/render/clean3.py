import cv2,numpy as np
Y0,Y1=1400,1660
def clean(f):
    band=f[Y0:Y1]
    g=cv2.cvtColor(band,cv2.COLOR_BGR2GRAY)
    hsv=cv2.cvtColor(band,cv2.COLOR_BGR2HSV)
    white=((g>190)&(hsv[...,1]<50)).astype(np.uint8)
    dark=(g<90).astype(np.uint8)
    core=white&cv2.dilate(dark,np.ones((7,7),np.uint8))
    # rows that belong to a text line
    rows=core.sum(1)
    rk=np.convolve((rows>25).astype(float),np.ones(9),'same')>0
    core=core*rk[:,None].astype(np.uint8)
    # glyph pixels = white pixels close to the core (fills stroke interiors)
    glyph=white&cv2.dilate(core,np.ones((5,5),np.uint8))
    m=cv2.dilate(glyph,np.ones((15,15),np.uint8))
    if m.any():
        b2=cv2.inpaint(band,m*255,6,cv2.INPAINT_TELEA)
        bl=cv2.GaussianBlur(b2,(0,0),2.5)
        mm=cv2.GaussianBlur(m.astype(np.float32),(0,0),3)[...,None]
        b2=(b2*(1-mm*0.7)+bl*mm*0.7).astype(np.uint8)
        f=f.copy();f[Y0:Y1]=b2
    return f,m
