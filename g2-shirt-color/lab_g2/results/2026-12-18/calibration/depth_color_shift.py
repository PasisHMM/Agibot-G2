import numpy as np, cv2, glob
res = []
for f in sorted(glob.glob("/root/calib/d150_0*.npy")):
    d = np.nan_to_num(np.load(f)); im = cv2.imread(f.replace(".npy", ".png"))
    g = cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    gx = np.abs(cv2.Sobel(g, cv2.CV_32F, 1, 0))
    person = ((d > 1.4) & (d < 2.1)).astype(np.uint8)
    best = []
    for y in range(80, 300):
        row = person[y, 200:420]
        xs = np.flatnonzero(np.diff(row.astype(int)) != 0) + 200
        if len(xs) < 2: continue
        L, R = xs[0] + 1, xs[-1]
        if R - L < 40: continue
        for e in (L, R):
            seg = gx[y, e - 15:e + 16]
            if seg.max() < 20: continue
            best.append(int(np.argmax(seg)) - 15)
    b = np.array(best)
    res.append(np.median(b))
    print(f.split("/")[-1], "edges", len(b), "color-minus-depth %.1f px, IQR %.1f..%.1f" % (np.median(b), *np.percentile(b, [25, 75])))
print("all frames median %.1f px" % np.median(res))
z = 1.72
print("if depth NOT aligned: offset %+.1f px, principal points %+.1f px; aligned: 0" % (306.37 * 0.0238 / z, 322.0 - 317.75))
