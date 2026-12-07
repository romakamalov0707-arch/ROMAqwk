import sys,os
sys.argv=['x','none'];sys.path.insert(0,'render')
from main import *
bg = studio_bg(540, 980, 0.3)
t1 = text_rgba((('САМОРЕЗДІҢ', 'w'),), 'black', 118, tracking=2)
t2 = text_rgba((('3 ТҮРІ', 'g'),), 'black', 210, tracking=4)
text_with_shadow(bg, t1, W/2, 470, sh_blur=14, sh_str=0.6, sh_dy=6)
text_with_shadow(bg, t2, W/2, 640, sh_blur=14, sh_str=0.6, sh_dy=6)
lineup(bg, 540, 1160, 0.5, labels=['гипсокартон', 'ағаш', 'металл'], lt=5, spacing=300)
wm = text_rgba((('AISULTAN ', 'w'), ('STROY', 'g')), 'black', 40, tracking=8)
over_center(bg, wm, W/2, 340)
img = np.clip((bg * vignette()) * 255, 0, 255).astype(np.uint8)
cv2.imwrite('out/cover.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 95])
