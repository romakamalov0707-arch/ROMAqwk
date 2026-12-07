import sys
sys.argv=['x','none'];sys.path.insert(0,'render')
import main3 as M3
M=M3.M
from lib import *
M.SRC = M.Src(1)
f = M3.src(0.45)
f = zoom(f, 1.06, 540, 1200)
g = (0.7 * (1 - np.linspace(0, 1, 1000)) ** 1.1)[:, None, None].astype(np.float32)
f[:1000] *= (1 - g)
wm = text_rgba((('AISULTAN ', 'w'), ('STROY', 'g')), 'black', 38, tracking=8)
over_center(f, wm, W/2, 330)
l1 = text_rgba((('МЕТРДІҢ ҰШЫ', 'w'),), 'black', 104, tracking=2)
l2 = text_rgba((('НЕГЕ БОС?', 'g'),), 'black', 150, tracking=3)
text_with_shadow(f, l1, W/2, 460, sh_blur=14, sh_str=0.85, sh_dy=5)
text_with_shadow(f, l2, W/2, 610, sh_blur=16, sh_str=0.85, sh_dy=6)
img = np.clip(f * M.VIGN * 255, 0, 255).astype(np.uint8)
cv2.imwrite('out3/cover.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 95])
