"""Read-only: head camera intrinsics and depth->color offset as the robot reports them (GDK 4.2.5)."""
import time
import agibot_gdk as g

g.gdk_init()
try:
    cam = g.Camera()
    time.sleep(3)
    for ct in ("kHeadColor", "kHeadDepth"):
        t = getattr(g.CameraType, ct, None)
        if t is None:
            print(ct, "not in CameraType"); continue
        try:
            print(ct, "shape", cam.get_image_shape(t))
        except Exception as e:
            print(ct, "shape failed", repr(e))
        try:
            k = cam.get_camera_intrinsic(t)
            print(ct, "intrinsic", list(k.intrinsic), "distortion", list(k.distortion))
            print(ct, "high_intrinsic", list(k.high_intrinsic), "high_distortion", list(k.high_distortion))
        except Exception as e:
            print(ct, "intrinsic failed", repr(e))
    tf = g.TF()
    time.sleep(1)
    for name in ("kHeadDepthToHeadColor", "kHeadDepthToHeadColorHigh", "kHeadRGBDToHeadLink3"):
        try:
            tr = tf.get_tf_from_sensor(getattr(g.SensorExtrinsicType, name))
            attrs = {a: getattr(tr, a) for a in dir(tr) if not a.startswith("_")}
            print(name, {a: (str(v) if not callable(v) else None) for a, v in attrs.items() if not callable(v)})
        except Exception as e:
            print(name, "failed", repr(e))
    cam.close_camera()
finally:
    g.gdk_release()
