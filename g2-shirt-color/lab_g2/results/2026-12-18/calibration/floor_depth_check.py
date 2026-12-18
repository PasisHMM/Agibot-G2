"""Read-only: head camera position and view direction in base_link."""
import time
import numpy as np
import agibot_gdk as g

def mat(tr):
    q, t = tr.rotation, tr.translation
    x, y, z, w = q.x, q.y, q.z, q.w
    R = np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                  [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                  [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])
    M = np.eye(4); M[:3, :3] = R; M[:3, 3] = [t.x, t.y, t.z]; return M

g.gdk_init()
try:
    tf = g.TF(); time.sleep(2)
    H = mat(tf.get_tf_from_base_link("head_link3"))
    C = mat(tf.get_tf_from_sensor(g.SensorExtrinsicType.kHeadRGBDToHeadLink3))
    for name, M in (("head_link3 * rgbd", H @ C), ("head_link3 * inv(rgbd)", H @ np.linalg.inv(C))):
        p, look = M[:3, 3], M[:3, 2]
        print(f"{name}: camera at x={p[0]:.3f} y={p[1]:.3f} z={p[2]:.3f}; optical axis (base_link) {np.round(look, 3)}, pitch down {np.degrees(np.arcsin(-look[2])):.1f} deg")
finally:
    g.gdk_release()
H=H; C=C

# shirt point of capture d150 -> base_link
M = H @ C
K = np.array([[306.3675, 0, 322.0013], [0, 306.4284, 198.7110], [0, 0, 1]])   # color intrinsics: depth arrives aligned to color (4.3)
for f in ("/root/calib/d150_000.npy", "/root/calib/d150_010.npy"):
    d = np.load(f)
    v, u = np.mgrid[105:165, 285:335]
    z = d[105:165, 285:335]
    ok = np.isfinite(z) & (z > 0.1)
    P = np.c_[(u[ok] - K[0, 2]) * z[ok] / K[0, 0], (v[ok] - K[1, 2]) * z[ok] / K[1, 1], z[ok], np.ones(ok.sum())]
    B = (M @ P.T).T
    x, y, h = np.median(B[:, 0]), np.median(B[:, 1]), np.median(B[:, 2])
    print(f"{f}: shirt in base_link x={x:.3f} y={y:.3f} height={h:.3f}; floor distance from camera {x - M[0, 3]:.3f} m; straight line {np.median(np.linalg.norm(P[:, :3], axis=1)):.3f} m")
    # floor check: pixels at the bottom of the picture should have height ~0 if base_link is at the floor
    v2, u2 = np.mgrid[360:395, 100:540]; z2 = d[360:395, 100:540]; ok2 = np.isfinite(z2) & (z2 > 0.1)
    P2 = np.c_[(u2[ok2] - K[0, 2]) * z2[ok2] / K[0, 0], (v2[ok2] - K[1, 2]) * z2[ok2] / K[1, 1], z2[ok2], np.ones(ok2.sum())]
    print("   floor near robot: median height", round(float(np.median((M @ P2.T)[2])), 3), "m, x", round(float(np.median((M @ P2.T)[0])), 3))

print("floor height vs distance (free floor left and right of the person, 20 frames):")
import glob
rows = []
for f in sorted(glob.glob("/root/calib/d150_0*.npy")):
    d = np.load(f)
    v, u = np.mgrid[200:400, 0:640]
    keep = (u < 250) | (u > 380)                 # not the person
    z = d[200:400, :]
    ok = np.isfinite(z) & (z > 0.1) & keep
    P = np.c_[(u[ok] - K[0, 2]) * z[ok] / K[0, 0], (v[ok] - K[1, 2]) * z[ok] / K[1, 1], z[ok], np.ones(ok.sum())]
    rows.append((M @ P.T).T[:, :3])
B = np.concatenate(rows)
for lo in (0.9, 1.4, 1.9, 2.4, 2.9, 3.4):
    s = B[(B[:, 0] >= lo) & (B[:, 0] < lo + 0.2) & (B[:, 2] < 0.3)]
    if len(s) > 200:
        h = np.median(s[:, 2]); hm = 1.65 - h
        print(f"  x {lo:.1f}-{lo+0.2:.1f} m: floor height {h*1000:+.0f} mm  ->  implied depth scale error {(-h)/1.65*100:+.1f} %  ({len(s)} pts)")
