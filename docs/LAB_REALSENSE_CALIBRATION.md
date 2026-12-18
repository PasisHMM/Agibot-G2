# Head camera calibration on the lab PC (Intel RealSense / G2 RGB-D camera)

**For:** Claude Code on the lab PC (`sf@Precision-5860-Tower`), working with the team member in the lab.
**Written:** 2026-12-18 on the laptop, from the lab commits up to `78c1c1f` (branch `feature/packman-dialogue`). Nothing in here has been run on the robot. The script in section 3 was tested only on synthetic data and the fake GDK in `tests/fake_gdk`; `capture-rs` and section 5 are untested.

**Result 2026-12-18:** done on the lab PC, see `g2-shirt-color/docs/reports/2026-12-18-lab-camera-calibration.md`. The head camera is an Orbbec Gemini 335Lg (section 5 does not apply); GDK 4.2.5 reads its factory calibration (`Camera.get_camera_intrinsic`, `TF.get_tf_from_sensor`).

**Goal:** know how far we can trust the camera's distance, geometry and color, and correct what is wrong. Measure first; change settings only if a measurement says so.

## 0. Read this first: the camera may not be an Intel RealSense

We have always called it a RealSense, but nobody has confirmed it.

- The calibration files for a G2 head camera in AgiBot's partner demo ([`superb-b/G2-robot-grasp-demo`, `sensor/`](https://github.com/superb-b/G2-robot-grasp-demo/tree/HEAD/sensor)) carry the serial `CPBCC530009E`. RealSense serials are normally digits only, so this points to another maker, possibly Orbbec. It is a hint, not proof.
- The GDK manual mentions a RealSense depth *format*, but never names the head camera.

**Why it matters:** the RealSense calibration tools (section 5) work only on an Intel D400 camera that is connected by USB to the PC running them. The robot's head camera reaches us through the GDK over the network, so those tools cannot see it from the lab PC.

| What you find in section 2 | Do |
|---|---|
| Robot head camera, any maker | Sections 3 and 4 (GDK, works for every maker) |
| A RealSense D400 plugged into the lab PC by USB | Section 5, then section 4 to check the result |
| Head camera is a RealSense inside the robot | Sections 3 and 4. Section 5 only if AgiBot confirms how to do it |
| Head camera is another maker | Sections 3 and 4. **Never** use section 5 on it |

## 1. Rules

- **The robot does not move.** No wave, no `--gesture`, no `mode_switch`, no head movement from the PC. One person stays at the emergency stop.
- **Do not stop robot processes** to get at the camera. On the robot, SSH commands are read-only. The team member logs in.
- **Do not write to camera flash** (`write_calibration`, "Burn", factory reset, firmware update) without the team member's explicit yes for that one step, after showing the before/after numbers and saving a backup.
- Do not delete or recreate `g2dev`. Do not run `sim/lab_stop.sh` for this; it removes `geniesim3`.
- Public repo: no pictures, names, camera serials or passwords in commits. Pictures stay in `~/g2_lab_results/calibration_<date>/`.
- Push only when the team member says so.

## 2. Identify the camera (10 min)

On the lab PC, for a camera plugged in by USB:
```bash
lsusb | grep -iE "intel|realsense|8086|orbbec|2bc5"
command -v rs-enumerate-devices && rs-enumerate-devices -s
```

On the robot (the team member opens the SSH session; read-only):
```bash
lsusb
ls -l /dev/v4l/by-id/ 2>/dev/null
ps aux | grep -iE "camera|realsense|orbbec" | grep -v grep
find / -name "intrinsic_head_front_*.json" -not -path "/proc/*" 2>/dev/null
find / -name "extrinsic_head_front_rgb_T_depth*.json" -not -path "/proc/*" 2>/dev/null
```
USB vendor `8086` is Intel, `2bc5` is Orbbec.

If the `find` commands return files, **these are the factory calibration of our own camera**. Copy them to `~/g2_lab_results/calibration_<date>/factory/` and compare the `SN` field with `CPBCC530009E`. A different serial means that the reference numbers below belong to another robot and ours must be used instead.

Reference values from the partner demo (its unit, not necessarily ours):

| | Color 640×400 | Depth 640×400 |
|---|---|---|
| fx, fy | 304.33, 304.19 | 309.91, 309.91 |
| cx, cy | 321.00, 199.25 | 314.5, 200.5 |
| k1, k2, p1, p2, k3 | -0.02988, 0.03333, -0.00085, 0.00023, -0.01135 | 0 |

Offset between color and depth: 23.8 mm sideways, almost no rotation. Our code uses `perception.fx: 304.3` from this table, for the bearing angle only.

## 3. Set up the check script (10 min)

Get the branch and start the container:
```bash
cd ~/Agibot-G2 && git status -sb && git pull --ff-only
docker start g2dev
```
The robot must be on and the cable connected, as for `g2_demo.sh`. `g2_app.py` must not be running.

The robot was updated on 2026-12-17 and the old GDK in `g2dev` stopped matching. It was fixed on 2026-12-18 by installing GDK 4.2.5. If the GDK fails after a later update, run `g2_demo.sh` once (step P5.2 reinstalls it).

Extract the script from this file and copy it into the container:
```bash
cd ~/Agibot-G2
sed -n '/^# BEGIN camera_check.py/,/^# END camera_check.py/p' docs/LAB_REALSENSE_CALIBRATION.md > /tmp/camera_check.py
docker cp /tmp/camera_check.py g2dev:/root/camera_check.py
```

Define a shortcut in the terminal. `cc` runs the script inside `g2dev`; results go to `/root/calib`. The empty `""` after `env.sh` matters: `env.sh` takes its first argument as the GDK folder, and without it the script's own arguments land there (`No module named 'agibot_gdk'`, found 2026-12-18):
```bash
cc() { docker exec g2dev bash -c 'source ~/.cache/agibot/app/env.sh "" >/dev/null; export PYTHONPATH=/root/g2_code/Agibot-G2/g2-shirt-color:$PYTHONPATH; mkdir -p /root/calib; cd /root/calib; python3 -u /root/camera_check.py "$@"' _ "$@"; }
cc capture test --count 1
```
Expected: `test_000 color (400, 640, 3) depth (400, 640)`. Write down both shapes. If Python reports `XML_SetHashSalt16Bytes`, add `export LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libexpat.so.1;` before `python3`.

If depth is `None`, stop the depth parts (4.1, 4.3) and note it. Color parts still work.

```python
# BEGIN camera_check.py
"""Camera checks: capture | capture-rs | board | depth | intrinsics | align | color. Only reads the camera."""
import argparse
import glob
import json
import time

import cv2
import numpy as np

# Reference values (partner demo unit). Replace with the factory files of OUR camera if they were found.
KC = np.array([[304.3285, 0, 321.0036], [0, 304.1882, 199.2457], [0, 0, 1]])
DC = np.array([-0.0298835635, 0.0333269909, -0.0008481279, 0.0002252425, -0.0113510583])
KD = np.array([[309.9097, 0, 314.5], [0, 309.9097, 200.5], [0, 0, 1]])
T = np.array([-0.0238107, 0.0000089, 0.0000492])   # rgb_T_depth; rotation (< 0.1 deg) ignored


def save(tag, i, color, depth):
    cv2.imwrite(f"{tag}_{i:03d}.png", color)
    if depth is not None:
        np.save(f"{tag}_{i:03d}.npy", depth)
    print(f"{tag}_{i:03d} color {color.shape} depth {None if depth is None else depth.shape}", flush=True)


def capture(a):
    from g2_adapter import G2Session
    with G2Session() as s:
        cam = s.open_camera()
        i = fails = 0
        while i < a.count and fails < 20:
            color, depth, _ = cam.read()
            if color is None:
                fails += 1
                time.sleep(0.5)
                continue
            save(a.tag, i, color, depth)
            i += 1
            if i < a.count:
                time.sleep(a.interval)
    if i < a.count:
        raise SystemExit(f"only {i} of {a.count} frames arrived")


def capture_rs(a):
    import pyrealsense2 as rs
    pipe, cfg = rs.pipeline(), rs.config()
    cfg.enable_stream(rs.stream.depth, 1280, 720, rs.format.z16, 15)
    cfg.enable_stream(rs.stream.color, 1280, 720, rs.format.bgr8, 15)
    prof = pipe.start(cfg)
    try:
        scale = prof.get_device().first_depth_sensor().get_depth_scale()
        print("color intrinsics:", prof.get_stream(rs.stream.color).as_video_stream_profile().get_intrinsics())
        align = rs.align(rs.stream.color)
        for _ in range(45):                       # let auto-exposure settle
            pipe.wait_for_frames()
        for i in range(a.count):
            f = align.process(pipe.wait_for_frames())
            depth = np.asanyarray(f.get_depth_frame().get_data()).astype(np.float32) * scale
            save(a.tag, i, np.asanyarray(f.get_color_frame().get_data()).copy(), depth)
            t = time.time()
            while time.time() - t < a.interval:   # keep the stream fresh between pictures
                pipe.wait_for_frames()
    finally:
        pipe.stop()


def board(a):
    """Chessboard with 9x6 inner corners, 25 mm squares, A4 landscape at 300 dpi."""
    sq = round(25 / 25.4 * 300)
    page = np.full((2480, 3508), 255, np.uint8)
    y0, x0 = (2480 - 7 * sq) // 2, (3508 - 10 * sq) // 2
    for r in range(7):
        for c in range(10):
            if (r + c) % 2 == 0:
                page[y0 + r * sq:y0 + (r + 1) * sq, x0 + c * sq:x0 + (c + 1) * sq] = 0
    cv2.imwrite("board_a4_300dpi.png", page)
    print("board_a4_300dpi.png: print at 100 %, then MEASURE the squares")


def roi(a, shape):
    h, w = shape[:2]
    if a.roi:
        return a.roi
    return [int(w * .4), int(h * .4), int(w * .6), int(h * .6)]


def depth_check(a):
    """Flat wall at a distance measured with a tape."""
    frames = [np.load(f) for f in sorted(glob.glob(a.tag + "_*.npy"))]
    if not frames:
        raise SystemExit("no depth files for this tag")
    x0, y0, x1, y1 = roi(a, frames[0].shape)
    k = KD[0, 0] * frames[0].shape[1] / 640 if a.fx is None else a.fx
    cx, cy = (KD[0, 2] * frames[0].shape[1] / 640, KD[1, 2] * frames[0].shape[0] / 400)
    med, rms, fill, tilt = [], [], [], []
    for d in frames:
        p = d[y0:y1, x0:x1]
        ok = np.isfinite(p) & (p > 0.1)
        fill.append(ok.mean())
        if ok.sum() < 100:
            continue
        v, u = np.nonzero(ok)
        z = p[ok].astype(float)
        good = abs(z - np.median(z)) < 0.15
        u, v, z = u[good], v[good], z[good]
        X = np.c_[(u + x0 - cx) * z / k, (v + y0 - cy) * z / k, np.ones(len(z))]
        c, *_ = np.linalg.lstsq(X, z, rcond=None)
        n = np.array([-c[0], -c[1], 1]) / np.linalg.norm([c[0], c[1], 1])
        med.append(c[2] * n[2])                   # perpendicular distance camera -> wall
        rms.append(np.std((z - X @ c) * n[2]))
        tilt.append(np.degrees(np.arccos(n[2])))
    if not med:
        raise SystemExit("almost no valid depth in the region")
    m = float(np.median(med))
    print(json.dumps({"tape_m": a.tape, "camera_m": round(m, 4), "error_mm": round((m - a.tape) * 1000, 1),
                      "error_percent": round((m / a.tape - 1) * 100, 2), "flatness_rms_mm": round(np.median(rms) * 1000, 1),
                      "valid_percent": round(np.mean(fill) * 100, 1), "wall_tilt_deg": round(np.median(tilt), 1),
                      "frames": len(med)}))


def intrinsics(a):
    obj = np.zeros((54, 3), np.float32)
    obj[:, :2] = np.mgrid[0:9, 0:6].T.reshape(-1, 2) * a.square_mm / 1000
    O, I, size = [], [], None
    for f in sorted(glob.glob(a.tag + "_*.png")):
        g = cv2.imread(f, cv2.IMREAD_GRAYSCALE)
        size = g.shape[::-1]
        ok, c = cv2.findChessboardCornersSB(g, (9, 6), flags=cv2.CALIB_CB_EXHAUSTIVE | cv2.CALIB_CB_ACCURACY)
        print(f, "board found" if ok else "NO board")
        if ok:
            O.append(obj)
            I.append(np.asarray(c, np.float32).reshape(-1, 1, 2))
    if len(O) < 12:
        raise SystemExit(f"only {len(O)} usable pictures, need at least 12 (better 20)")
    rms, K, D, *_ = cv2.calibrateCamera(O, I, size, None, None)
    cover = np.ptp(np.concatenate(I).reshape(-1, 2), axis=0) / np.array(size) * 100
    print(json.dumps({"pictures": len(O), "rms_px": round(rms, 3), "fx": round(K[0, 0], 2), "fy": round(K[1, 1], 2),
                      "cx": round(K[0, 2], 2), "cy": round(K[1, 2], 2), "dist": np.round(D.ravel()[:5], 5).tolist(),
                      "image_covered_percent": np.round(cover).tolist()}))


def warp(d, t, shape):
    """Depth picture -> color picture, with the offset t."""
    v, u = np.nonzero(np.isfinite(d) & (d > 0.1))
    z = d[v, u].astype(float)
    P = np.c_[(u - KD[0, 2]) * z / KD[0, 0], (v - KD[1, 2]) * z / KD[1, 1], z] + t
    q = cv2.projectPoints(P, np.zeros(3), np.zeros(3), KC, DC)[0].reshape(-1, 2).round().astype(int)
    h, w = shape[:2]
    ok = (q[:, 0] >= 0) & (q[:, 0] < w) & (q[:, 1] >= 0) & (q[:, 1] < h)
    out = np.full((h, w), np.inf, np.float32)
    np.minimum.at(out, (q[ok, 1], q[ok, 0]), P[ok, 2])
    out[~np.isfinite(out)] = 0
    # gaps beside an object show the background: fill them with the farthest depth nearby
    return np.where(out > 0, out, cv2.dilate(out, np.ones((3, 25)))).astype(np.float32)


def align_check(a):
    color = cv2.imread(f"{a.tag}_000.png")
    d = np.load(f"{a.tag}_000.npy")
    if color.shape[:2] != (400, 640) or d.shape != (400, 640):
        raise SystemExit(f"reference values are for 640x400, got color {color.shape}, depth {d.shape}")
    # left/right object edges only: the cameras sit side by side, so the shift is horizontal
    g = cv2.GaussianBlur(cv2.cvtColor(color, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    gx, gy = abs(cv2.Sobel(g, cv2.CV_32F, 1, 0)), abs(cv2.Sobel(g, cv2.CV_32F, 0, 1))
    edge = np.where((cv2.Canny(g, 40, 120) > 0) & (gx > gy), 255, 0).astype(np.uint8)
    dist = cv2.distanceTransform(255 - edge, cv2.DIST_L2, 5)
    for name, m in (("as_is", np.nan_to_num(d)), ("offset", warp(d, T, color.shape)), ("offset_reversed", warp(d, -T, color.shape))):
        m = m.astype(np.float32)
        e = np.zeros(m.shape, bool)
        left, right = m[:, :-1], m[:, 1:]
        step = (left > 0.1) & (right > 0.1) & (abs(left - right) > 0.25) & (np.minimum(left, right) < a.max_m)
        e[:, 1:] = step
        e[:8] = e[-8:] = e[:, :8] = e[:, -8:] = False
        view = color.copy()
        view[e] = (0, 0, 255)
        cv2.imwrite(f"{a.tag}_align_{name}.png", view)
        print(name, "mean distance depth edge -> color edge:", round(float(np.minimum(dist[e], 15).mean()), 2) if e.any() else None, "px,", int(e.sum()), "edge px")


def color_check(a):
    for f in sorted(glob.glob(a.tag + "_[0-9][0-9][0-9].png")):
        im = cv2.imread(f)
        x0, y0, x1, y1 = roi(a, im.shape)
        b, g, r = im[y0:y1, x0:x1].reshape(-1, 3).mean(0)
        clip = (im[y0:y1, x0:x1].max(2) >= 250).mean() * 100
        print(json.dumps({"file": f, "rgb": [round(r), round(g), round(b)], "R/G": round(r / max(g, 1), 3),
                          "B/G": round(b / max(g, 1), 3), "clipped_percent": round(clip, 1), "frame_mean": round(im.mean())}))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("capture", capture), ("capture-rs", capture_rs), ("board", board), ("depth", depth_check),
                     ("intrinsics", intrinsics), ("align", align_check), ("color", color_check)):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        if name != "board":
            p.add_argument("tag")
        if name.startswith("capture"):
            p.add_argument("--count", type=int, default=10)
            p.add_argument("--interval", type=float, default=0.2)
        if name in ("depth", "color"):
            p.add_argument("--roi", type=int, nargs=4, metavar=("X0", "Y0", "X1", "Y1"))
        if name == "depth":
            p.add_argument("--tape", type=float, required=True, help="measured distance in meters")
            p.add_argument("--fx", type=float, help="depth focal length in px, if not the reference value")
        if name == "intrinsics":
            p.add_argument("--square-mm", type=float, default=25.0)
        if name == "align":
            p.add_argument("--max-m", type=float, default=1.2, help="use only objects nearer than this")
    args = ap.parse_args()
    args.fn(args)
# END camera_check.py
```

## 4. Measure

The pass limits here are our own targets for this demo, not manufacturer limits.

### 4.1 Distance (most important, 20 min)

**Why:** the wave starts only when the person is at least 1.5 m away. On 2026-12-18 it started at 1.56 m and 1.61 m, so an error of 4–7 % would change that decision.

1. Use a flat, matte wall or a large board with some texture. No glass, no shiny or black surface. Nobody in view.
2. Measure with a tape from the front of the head camera, **along the direction the camera looks**, to the surface. The head looks slightly down, so a board tilted to face the camera is better than a wall.
3. Record at 1.0, 1.5, 2.0 and 3.0 m:
   ```bash
   cc capture d150 --count 20
   cc depth d150 --tape 1.50
   ```
   Use `d100`, `d200`, `d300` for the others. The board must fill the middle fifth of the picture, otherwise pass `--roi X0 Y0 X1 Y1`.

| Result | Target | If not |
|---|---|---|
| `error_percent` | within ±2 % at 1.0–2.0 m, ±3 % at 3.0 m | repeat the tape measurement, then see below |
| `valid_percent` | above 90 | change surface or light |
| `wall_tilt_deg` | below 10 | turn the board toward the camera and repeat |
| `flatness_rms_mm` | below 20 at 2 m | note it; the program uses a median, so noise matters less than a constant error |

**What to do with the error:**
- All within target: change nothing.
- The same **percentage** at every distance: a scale error. Propose a correction factor `tape / camera` for `decode_depth_m()` in `g2_adapter.py`.
- The same **millimeters** at every distance: an offset. First check where the tape started.
- Until a correction is confirmed, the safe choice is a larger `--gesture-min-distance`. Example: if the camera reads 5 % too far, use 1.6 instead of 1.5.

### 4.2 Lens geometry (30 min)

**Why:** only the bearing angle and 4.3 need it. Skip it if our camera's factory files were found in section 2 and 4.3 looks good.

1. Create the board and copy it to the host: `cc board` then `docker cp g2dev:/root/calib/board_a4_300dpi.png ~/g2_lab_results/`.
2. Print at 100 % (no "fit to page") and glue it to something stiff. Measure across 8 squares, divide by 8.
3. Hold it 0.4–0.7 m from the camera, which is within reach of the arms: no robot program may run, and the person at the emergency stop watches the whole time. Take 25 pictures, 3 s apart, while moving it:
   ```bash
   cc capture board --count 25 --interval 3
   cc intrinsics board --square-mm 25.0
   ```
   Cover the middle, all four corners and both edges. Tilt the board 20–40° in different directions. Hold still at each picture.

Good result: at least 12 pictures found, `rms_px` below 0.5, `image_covered_percent` at least 70 (width) and 60 (height).

Compare `fx`, `fy` with the factory or reference values. Within 2 %: keep the existing values. More than 2 % apart: repeat once with new pictures. If it stays, report it and propose a new `perception.fx`.

### 4.3 Does depth line up with color? (15 min)

**Why:** `pipeline.py` lays the depth picture directly over the color picture. With the reference values the true shift is only 1 to 6 pixels at 1.5 m, depending on the place in the picture. That hardly matters for a median over the whole torso, but it does for cutting out the background (lab plan of 2026-12-18, part D).

1. Put a box with straight vertical edges **0.7 m** away, in the **right half** of the picture, where the shift is largest (about 8 px). It should contrast with the background, which must be at least 1 m behind it. This is within reach of the arms: place it only while the robot stands still and the person at the emergency stop watches, then step back. Nothing may move; color and depth are not taken at the same instant.
2. Run:
   ```bash
   cc capture align --count 1
   cc align align
   ```
3. Copy out the three pictures `align_align_*.png` and look at them. Red lines are depth edges; they should lie on the object's outline.

The smallest number should agree with what you see. A difference below 1.5 px between two rows is not a result; repeat with the box further to the right. `as_is` best: the robot already aligns depth, so keep the code. `offset` or `offset_reversed` clearly best: depth is not aligned, and the winner tells us the direction. Report it, and do not change `pipeline.py` in the same session.

### 4.4 Color and brightness (30 min)

**Why:** this is what the visitor notices. The robot got 4 of 5 colors right on 2026-12-18.

**Check the one wrong answer first.** person2 wore red, and the robot said gray. The logged torso color was (94, 96, 101), which is truly gray. Half a minute later the person in red measured (84, 36, 39), and person5 in gray measured (95, 99, 104). So the robot may have looked at **someone else**, not misread red. Open the picture of 14:53:19 UTC in `G2_results_20261218_155101.tar.gz` (lab PC only). If another person is marked as the target, this is a target selection problem and color calibration will not fix it.

Then measure:
1. Hold a photographic gray card, or plain matte white paper, at chest height 1.5 m away, facing the camera. It must fill the region you measure.
2. Take it in the normal demo light, with a window or lamp behind it, and with light from the robot's side:
   ```bash
   cc capture gray_normal --count 5
   cc color gray_normal --roi 290 170 350 230
   ```
   Adjust `--roi` to lie inside the card. Repeat as `gray_back` and `gray_front`.
3. Repeat with fabrics or shirts in red, dark green, navy, black, beige and gray. Write down the real color for each.

| What you see on the gray card | Meaning | Action |
|---|---|---|
| `R/G` and `B/G` between 0.93 and 1.07 | no real color cast | nothing |
| the same cast in every light | camera white balance | propose a fixed correction, test it on the saved pictures |
| a different cast per light | room light | keep `filters.white_balance: true`, use steady light |
| card much darker in `gray_back` | backlight | test `configs/robot_face_exposure.yaml`, see below |
| `clipped_percent` above 1 | too bright | move the lamp, or measure again |

On all runs so far the program's brightness gain stayed at 1.0, so it corrected nothing.

To compare exposure settings, use people pictures with known colors (`<time>_raw.png`), as in the 2026-12-18 lab plan, step C3. Keep the face profile only if it gets more colors right and does not turn black into gray.

The published GDK camera API has no function for exposure, gain or white balance. Check whether GDK 4.2.5 added one:
```bash
docker exec g2dev bash -c 'source ~/.cache/agibot/app/env.sh >/dev/null; python3 -c "
import agibot_gdk as g
print([m for m in dir(g.Camera) if m[0] != \"_\"])
print([m for m in dir(g) if \"xtrinsic\" in m or \"ntrinsic\" in m or \"TF\" in m])
print([m for m in dir(getattr(g, \"SensorExtrinsicType\", object)) if m[0] == \"k\"])"'
```
If a setter exists, report it and ask before calling it.

## 5. Only for an Intel RealSense D400 connected by USB to the lab PC

Skip this section unless section 2 showed one. Close every other program that uses the camera. Use a USB 3 port and cable.

### 5.1 Install and back up
```bash
python3 -m venv ~/rs_calib && ~/rs_calib/bin/pip install pyrealsense2 opencv-python numpy
mkdir -p ~/g2_lab_results/calibration_$(date +%F) && cd ~/g2_lab_results/calibration_$(date +%F)
~/rs_calib/bin/python - <<'EOF'
import json, pyrealsense2 as rs
devs = list(rs.context().query_devices())
assert len(devs) == 1, f"need exactly one RealSense, found {len(devs)}"
d = devs[0]
for k in (rs.camera_info.name, rs.camera_info.firmware_version, rs.camera_info.usb_type_descriptor):
    print(k, d.get_info(k))
json.dump(list(d.as_auto_calibrated_device().get_calibration_table()), open("calibration_backup.json", "w"))
print("backup saved")
EOF
```
Do not go on without `calibration_backup.json`.

### 5.2 Measure before
Use the same script with `capture-rs` instead of `capture`, then `depth` as in 4.1:
```bash
~/rs_calib/bin/python /tmp/camera_check.py capture-rs before150 --count 20
~/rs_calib/bin/python /tmp/camera_check.py depth before150 --tape 1.50 --fx 640
```
Replace `640` with the `fx` that `capture-rs` prints. Depth is already aligned to color here, so skip 4.3. If the error is within target, stop: no calibration is needed.

### 5.3 On-chip calibration (does not write to the camera)
Point the camera at a flat, textured, matte surface that fills the view. Nothing may move.
```bash
~/rs_calib/bin/python - <<'EOF'
import json, pyrealsense2 as rs
pipe, cfg = rs.pipeline(), rs.config()
cfg.enable_stream(rs.stream.depth, 256, 144, rs.format.z16, 90)
dev = pipe.start(cfg).get_device()
try:
    args = json.dumps({"calib type": 0, "speed": 2, "scan parameter": 0})
    table, health = dev.as_auto_calibrated_device().run_on_chip_calibration(args, 30000)
    json.dump(list(table), open("calibration_new.json", "w"))
    print("health:", health)
finally:
    pipe.stop()
EOF
```
Intel's guide: a health value between -0.25 and 0.25 is nearly optimal, so keep the current calibration. Beyond 0.25, a new calibration can help. Beyond 1, the camera needs it. This corrects depth only, not the color camera.

Run it three times. If the values jump around, improve the surface or the light before trusting them.

### 5.4 Write it, only with the team member's yes
Show the health values and the 5.2 error, name the camera, and say that this changes the stored calibration. After a clear yes:
```bash
~/rs_calib/bin/python - <<'EOF'
import json, pyrealsense2 as rs
a = rs.context().query_devices()[0].as_auto_calibrated_device()
a.set_calibration_table(json.load(open("calibration_new.json")))
a.write_calibration()
print("written")
EOF
```
Unplug and replug the camera, then repeat 5.2 at all distances with the tag `after…`. If it is not better, run the same block with `calibration_backup.json` to go back.

If a constant distance error remains, the next step is a *tare* calibration against a measured distance. Follow [Intel's self-calibration guide](https://dev.realsenseai.com/docs/self-calibration-for-depth-cameras) for it, and ask before writing.

## 6. Finish

Copy the results out of the container:
```bash
mkdir -p ~/g2_lab_results/calibration_$(date +%F)
docker cp g2dev:/root/calib/. ~/g2_lab_results/calibration_$(date +%F)/
```

Write `g2-shirt-color/docs/reports/<date>-lab-camera-calibration.md` with:
- [ ] camera maker and model, how it was identified, whether factory files were found (no serial numbers)
- [ ] GDK version, color and depth shape
- [ ] 4.1: tape, camera, error for every distance, and the proposed correction or "none"
- [ ] 4.2: pictures used, `rms_px`, fx/fy compared with the reference (or "skipped")
- [ ] 4.3: the three numbers and what the pictures show
- [ ] 4.4: what the 14:53:19 picture shows, gray card values per light, fabric table with real color and measured RGB
- [ ] section 5: health values, before/after, whether anything was written (or "not applicable")
- [ ] what was not done, and questions for AgiBot

Before committing: `git status` and `git diff --cached --stat` show no pictures, `.npy` files, names or serials. Commit the report on its own. Make code or config changes in a separate commit, with `pytest` run first.

**Questions for AgiBot:** Which head camera model is it? Is `kHeadDepth` already aligned to `kHeadColor`? Can exposure and white balance be set? Is there a supported way to recalibrate the camera in the robot?
