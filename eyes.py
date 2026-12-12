"""Eye contact: Zen's particle entity looks at you.

Only when you turn it on ("eye contact on" or the EYES button in Zen's window), Zen opens
your webcam, finds your face with Google's MediaPipe face detector, and sends just two
numbers to the Unity window: where your head is, left/right and up/down. The entity's
bright nucleus then follows you around the room. Frames are never saved, sent anywhere
or shown; "eye contact off" (or closing Zen) closes the camera.

When eye contact is off, the entity follows your mouse pointer instead (that part lives
in Unity and needs no camera).

The face model (~230 KB) is downloaded once from Google's MediaPipe model store into
models/ the first time you turn eye contact on.
"""

import os
import threading
import time
import urllib.request

from skills import skill, publish

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/face_detector/"
             "blaze_face_short_range/float16/latest/blaze_face_short_range.tflite")
MODEL = os.path.join(HERE, "models", "blaze_face_short_range.tflite")

_state = {"on": False, "stop": None, "thread": None, "seen": 0.0, "error": ""}
_lock = threading.Lock()


def to_gaze(cx, cy, gain=1.7):
    """Turn a face centre in the camera picture (0..1, from the top left) into where Zen
    should look on screen (-1..1, right and up positive).

    The webcam sees you mirrored: when you lean to your right you appear on the left of
    the picture, so x is flipped. Small head moves are amplified a little (gain) so the
    entity clearly follows you without you having to walk across the room."""
    x = (0.5 - float(cx)) * 2 * gain
    y = (0.5 - float(cy)) * 2 * gain
    return max(-1.0, min(1.0, round(x, 3))), max(-1.0, min(1.0, round(y, 3)))


def ensure_model():
    """Download the small face model once. Returns its path, or raises with a plain reason."""
    if os.path.exists(MODEL) and os.path.getsize(MODEL) > 10000:
        return MODEL
    os.makedirs(os.path.dirname(MODEL), exist_ok=True)
    tmp = MODEL + ".part"
    with urllib.request.urlopen(MODEL_URL, timeout=30) as r, open(tmp, "wb") as f:
        f.write(r.read())
    os.replace(tmp, MODEL)
    return MODEL


class FaceFinder:
    """MediaPipe's face detector: give it a camera frame, get back the biggest face's centre."""

    def __init__(self, model_path=None):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision
        self._mp = mp
        options = vision.FaceDetectorOptions(
            base_options=BaseOptions(model_asset_path=model_path or ensure_model()),
            min_detection_confidence=0.5)
        self._detector = vision.FaceDetector.create_from_options(options)

    def find(self, frame_bgr):
        """(cx, cy) of the largest face as 0..1 of the picture, or None if nobody is there."""
        import cv2
        h, w = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        found = self._detector.detect(image).detections
        if not found:
            return None
        box = max((d.bounding_box for d in found), key=lambda b: b.width * b.height)
        return (box.origin_x + box.width / 2) / w, (box.origin_y + box.height / 2) / h

    def close(self):
        try:
            self._detector.close()
        except Exception:
            pass


def _open_camera():
    import cv2
    cam = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cam.isOpened():
        cam.release()
        return None
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
    return cam


def _loop(stop, finder, camera, fps=15):
    """Read frames, find the face, send where it is. Runs until stop is set."""
    last = None
    lost_sent = False
    try:
        while not stop.is_set():
            started = time.time()
            ok, frame = camera.read()
            if not ok:
                time.sleep(0.2)
                continue
            spot = finder.find(frame)
            if spot:
                gaze = to_gaze(*spot)
                _state["seen"] = time.time()
                lost_sent = False
                if last is None or abs(gaze[0] - last[0]) + abs(gaze[1] - last[1]) > 0.01:
                    publish("gaze", {"x": gaze[0], "y": gaze[1], "seen": True})
                    last = gaze
            elif not lost_sent and time.time() - _state["seen"] > 1.5:
                publish("gaze", {"x": 0, "y": 0, "seen": False})   # nobody there: Zen looks ahead
                lost_sent, last = True, None
            time.sleep(max(0.0, 1 / fps - (time.time() - started)))
    finally:
        camera.release()
        finder.close()


def start(finder=None, camera=None):
    """Turn eye contact on. finder/camera can be swapped for fakes in tests."""
    with _lock:
        if _state["on"]:
            return "Eye contact is already on."
        try:
            finder = finder or FaceFinder()
        except ImportError:
            return "Eye contact needs MediaPipe: run  pip install mediapipe  in Zen's folder."
        except Exception as e:
            return f"I couldn't load the face model ({type(e).__name__}). Check the internet once, then try again."
        camera = camera or _open_camera()
        if camera is None:
            finder.close()
            return "I couldn't open your webcam. Is another app using it, or is camera access off in Windows privacy settings?"
        stop = threading.Event()
        thread = threading.Thread(target=_loop, args=(stop, finder, camera), daemon=True, name="zen-eyes")
        _state.update(on=True, stop=stop, thread=thread, seen=0.0)
        thread.start()
    publish("eyes", {"on": True})
    return "Eye contact is on. I'm using your webcam only to see where you are; nothing is recorded or saved."


def stop():
    with _lock:
        if not _state["on"]:
            publish("eyes", {"on": False})
            return "Eye contact is already off. I'm following your mouse pointer instead."
        _state["stop"].set()
        thread = _state["thread"]
        _state.update(on=False, stop=None, thread=None)
    if thread:
        thread.join(timeout=3)
    publish("gaze", {"x": 0, "y": 0, "seen": False})
    publish("eyes", {"on": False})
    return "Eye contact is off and the webcam is closed. I'll follow your mouse pointer instead."


def is_on():
    return _state["on"]


@skill("Turn eye contact on or off: with it on, Zen's particle entity uses the webcam (MediaPipe face "
       "detection, nothing recorded) to look at the user and follow them around the room.",
       {"on": {"type": "boolean", "description": "true to turn eye contact on, false to turn it off."}},
       required=["on"])
def eye_contact(on):
    return start() if str(on).lower() not in ("false", "off", "0", "no") else stop()
