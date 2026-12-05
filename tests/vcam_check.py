"""Windows CI: send red frames to the installed camera and read them back through DirectShow."""
import subprocess
import threading
import time

import numpy as np
import pyvirtualcam

stop = threading.Event()
with pyvirtualcam.Camera(width=1280, height=720, fps=30, backend="unitycapture",
                         device="Dip Web Cam") as cam:
    def feed():
        frame = np.zeros((720, 1280, 3), np.uint8)
        frame[:, :, 0] = 255
        while not stop.is_set():
            cam.send(frame)
            time.sleep(1 / 30)

    thread = threading.Thread(target=feed)
    thread.start()
    try:
        raw = subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-f", "dshow", "-i", "video=Dip Web Cam",
             "-frames:v", "60", "-vf", "scale=64:36", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            capture_output=True, check=True, timeout=60).stdout
    finally:
        stop.set()
        thread.join()

last = np.frombuffer(raw[-64 * 36 * 3:], np.uint8).reshape(36, 64, 3)
r, g, b = last.reshape(-1, 3).mean(axis=0)
print("mean colour read back:", r, g, b)
assert r > 200 and g < 50 and b < 50, "virtual camera did not deliver the sent picture"
