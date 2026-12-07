import cv2,numpy as np
A='assets/'
rng=np.random.default_rng(7)
def upscale(name,length):
    im=cv2.imread(A+f'{name}_cut.png',cv2.IMREAD_UNCHANGED)
    # trim to alpha bbox
    ys,xs=np.nonzero(im[:,:,3]>10);im=im[ys.min():ys.max()+1,xs.min():xs.max()+1]
    s=length/im.shape[0]
    up=cv2.resize(im,None,fx=s,fy=s,interpolation=cv2.INTER_LANCZOS4)
    rgb=up[:,:,:3].astype(np.float32);bl=cv2.GaussianBlur(rgb,(0,0),1.6)
    rgb=np.clip(rgb+(rgb-bl)*0.9,0,255)
    a=cv2.GaussianBlur(up[:,:,3],(0,0),0.8)
    out=np.dstack([rgb.astype(np.uint8),a]);cv2.imwrite(A+f'{name}_hi.png',out);return out.shape
# keep true relative sizes: black 724, yellow 712, silver ~460 px in photo -> factor 1.75
for n in ['black','yellow','silver']:
    im=cv2.imread(A+f'{n}_cut.png',cv2.IMREAD_UNCHANGED);ys,xs=np.nonzero(im[:,:,3]>10)
    print(n,upscale(n,int((ys.max()-ys.min())*1.75)))
W,H=1080,1920
def noise(h,w,sig):
    n=rng.normal(0,1,(h,w)).astype(np.float32);return cv2.GaussianBlur(n,(0,0),sig) if sig>0 else n
# drywall core: off-white gypsum, granular
h=400
core=np.full((h,W,3),(214,219,222),np.float32)  # BGR
g=noise(h,W,0.7)*6+noise(h,W,2.5)*5
core+=g[...,None]
# little pores
pores=(rng.random((h,W))<0.004).astype(np.float32);pores=cv2.GaussianBlur(pores,(0,0),1.2)*120
core-=pores[...,None]
cv2.imwrite(A+'tex_gypsum.png',np.clip(core,0,255).astype(np.uint8))
# paper face
paper=np.full((40,W,3),(196,203,207),np.float32)+ (noise(40,W,0.6)*4+noise(40,W,4)*3)[...,None]
cv2.imwrite(A+'tex_paper.png',np.clip(paper,0,255).astype(np.uint8))
# galvanized steel: spangle pattern + brushed
def steel(h,w,base=(168,170,172)):
    s=np.full((h,w,3),base,np.float32)
    # spangle: voronoi-ish blocks via upscaled random tiles
    sp=cv2.resize(rng.normal(0,1,(h//18+1,w//18+1)).astype(np.float32),(w,h),interpolation=cv2.INTER_NEAREST)
    sp=cv2.GaussianBlur(sp,(0,0),1.0)*7
    br=cv2.GaussianBlur(rng.normal(0,1,(h,w)).astype(np.float32),(0,0),sigmaX=25,sigmaY=0.6)*10
    s+=(sp+br)[...,None];return np.clip(s,0,255).astype(np.uint8)
cv2.imwrite(A+'tex_steel.png',steel(300,W))
# wood: from real wall in source (left strip of frame at 24.1s), rotate to horizontal grain
cap=cv2.VideoCapture('src.mov');cap.set(cv2.CAP_PROP_POS_FRAMES,int(24.1*60));ok,f=cap.read()
strip=f[0:1900,0:390]
rot=cv2.rotate(strip,cv2.ROTATE_90_CLOCKWISE)  # 390 x 1900 -> horizontal grain
wood=cv2.resize(rot,(1900*1,390))
cv2.imwrite(A+'tex_wood.png',wood)
print('ok')
