import sys
sys.argv=['x','none'];sys.path.insert(0,'render')
import main2 as M
from lib import *
M.SRC = M.Src(1100)
f = M.src(18.6)
f = zoom(f, 1.05, 540, 900)
f[:900] *= (1 - (0.62 * (1 - np.linspace(0, 1, 900)) ** 1.2)[:, None, None])
wm = text_rgba((('AISULTAN ', 'w'), ('STROY', 'g')), 'black', 38, tracking=8)
over_center(f, wm, W/2, 330)
l1 = text_rgba((('ҮЙДЕ БОЛУ КЕРЕК', 'w'),), 'black', 80, tracking=2)
l2 = text_rgba((('6 ИНСТРУМЕНТ', 'g'),), 'black', 118, tracking=3)
text_with_shadow(f, l1, W/2, 440, sh_blur=14, sh_str=0.8, sh_dy=5)
text_with_shadow(f, l2, W/2, 560, sh_blur=16, sh_str=0.8, sh_dy=6)
pr = text_rgba((('6 000 ₸', 'dark'),), 'black', 64, tracking=2)
pill = rounded_rect(pr.shape[1] + 80, 104, 52, GOLD, 1.0)
over_center(f, pill, W/2, 690); over_center(f, pr, W/2, 690)
img = np.clip(f * M.VIGN * 255, 0, 255).astype(np.uint8)
cv2.imwrite('out2/cover.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 95])
