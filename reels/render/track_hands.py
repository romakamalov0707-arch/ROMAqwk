import cv2,numpy as np,json
cap=cv2.VideoCapture('src.mov');res=[]
for n in range(0,130):
    ok,f=cap.read()
    roi=f[1100:1750]
    ycc=cv2.cvtColor(roi,cv2.COLOR_BGR2YCrCb)
    m=((ycc[...,1]>138)&(ycc[...,1]<178)&(ycc[...,2]>80)&(ycc[...,2]<128)&(ycc[...,0]>135)).astype(np.uint8)
    m=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((5,5),np.uint8))
    k,lab,st,cen=cv2.connectedComponentsWithStats(m)
    comps=sorted([(st[i,4],i) for i in range(1,k) if st[i,4]>800],reverse=True)[:2]
    if len(comps)<2: res.append(None);continue
    pts=[]
    for a,i in comps:
        x,y,w,h,_=st[i]; pts.append((cen[i][0],y+1100,x,x+w))
    pts.sort()
    res.append(dict(n=n,lx=float(pts[0][0]),rx=float(pts[1][0]),top=int(min(p[1] for p in pts))))
json.dump(res,open('render/hands.json','w'))
for r in res[::6]: print(r and (r['n'],int(r['lx']),int(r['rx']),int(r['top'])))
