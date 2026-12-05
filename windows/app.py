"""Dip Web Cam for Windows: shows the phone camera and feeds a virtual webcam."""
import io
import json
import os
import sys
import threading
import tkinter as tk
from tkinter import ttk

import numpy as np
from PIL import Image, ImageOps, ImageTk

import receiver

try:
    import pyvirtualcam
except ImportError:
    pyvirtualcam = None

SIZE = (1280, 720)
CONFIG = os.path.join(os.path.expanduser("~"), ".dipwebcam.json")


def prepare(jpeg, rotate, mirror):
    """Decode a frame and fit it into the fixed webcam size."""
    img = Image.open(io.BytesIO(jpeg)).convert("RGB")
    if rotate:
        img = img.rotate(-rotate, expand=True)
    if mirror:
        img = ImageOps.mirror(img)
    return ImageOps.pad(img, SIZE, color="black")


def open_virtual_camera():
    if pyvirtualcam is None:
        return None, "Preview only: virtual camera support is missing."
    try:
        cam = pyvirtualcam.Camera(width=SIZE[0], height=SIZE[1], fps=30,
                                 backend="unitycapture", device="Dip Web Cam")
        return cam, "Webcam ready. Choose '%s' in your browser or app." % cam.device
    except Exception:
        return None, "Preview only: camera driver missing. Run DipWebCam-Setup.exe again."


class App:
    def __init__(self, root):
        self.root = root
        self.stop_event = None
        self.latest = None
        self.status = "Open Dip Web Cam on your phone, then press Find phone."
        self.rotate = 0
        self.mirror = False
        self.phones = {}
        try:
            with open(CONFIG, encoding="utf-8") as f:
                saved = json.load(f)
        except (OSError, ValueError):
            saved = {}

        root.title("Dip Web Cam")
        root.resizable(False, False)
        bar = ttk.Frame(root, padding=8)
        bar.pack(fill="x")
        ttk.Label(bar, text="Phone IP").pack(side="left")
        self.host = ttk.Combobox(bar, width=26)
        self.host.set(saved.get("host", ""))
        self.host.pack(side="left", padx=4)
        self.find_btn = ttk.Button(bar, text="Find phone", command=self.find)
        self.find_btn.pack(side="left")
        ttk.Label(bar, text="PIN").pack(side="left", padx=(12, 4))
        self.pin = ttk.Entry(bar, width=8)
        self.pin.insert(0, saved.get("pin", ""))
        self.pin.pack(side="left")
        self.connect_btn = ttk.Button(bar, text="Connect", command=self.toggle)
        self.connect_btn.pack(side="left", padx=8)
        ttk.Button(bar, text="Paste", command=self.paste).pack(side="left", padx=(0, 4))
        ttk.Button(bar, text="Rotate", command=self.do_rotate).pack(side="left")
        ttk.Button(bar, text="Mirror", command=self.do_mirror).pack(side="left", padx=4)

        self.view = tk.Canvas(root, width=640, height=360, bg="black", highlightthickness=0)
        self.view.pack()
        self.label = ttk.Label(root, padding=8)
        self.label.pack(fill="x")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.tick()

    def paste(self):
        try:
            ip, pin = receiver.parse_pasted(self.root.clipboard_get())
        except tk.TclError:
            ip = pin = None
        if ip:
            self.host.set(ip)
        if pin:
            self.pin.delete(0, "end")
            self.pin.insert(0, pin)
        self.status = "Pasted." if ip or pin else "The clipboard has no IP or PIN."

    def do_rotate(self):
        self.rotate = (self.rotate + 90) % 360

    def do_mirror(self):
        self.mirror = not self.mirror

    def find(self):
        self.find_btn.state(["disabled"])
        self.status = "Searching..."
        result = []
        worker = threading.Thread(target=lambda: result.extend(receiver.discover()), daemon=True)
        worker.start()

        def done():
            if worker.is_alive():
                self.root.after(100, done)
                return
            self.find_btn.state(["!disabled"])
            self.phones = {"%s (%s)" % (n, ip): (ip, port) for n, ip, port in result}
            self.host["values"] = list(self.phones)
            if self.phones:
                self.host.current(0)
                self.status = "Phone found. Enter its PIN and press Connect."
            else:
                self.status = "No phone found. Type the IP shown on the phone."
        done()

    def toggle(self):
        if self.stop_event:
            self.stop_event.set()
            self.stop_event = None
            self.latest = None
            self.connect_btn["text"] = "Connect"
            self.status = "Disconnected."
            return
        text = self.host.get().strip()
        pin = self.pin.get().strip()
        host, port = self.phones.get(text, (text, receiver.HTTP_PORT))
        if not host or not (pin.isdigit() and len(pin) == 6):
            self.status = "Enter the phone IP and the 6-digit PIN."
            return
        try:
            with open(CONFIG, "w", encoding="utf-8") as f:
                json.dump({"host": host, "pin": pin}, f)
        except OSError:
            pass
        self.stop_event = threading.Event()
        self.connect_btn["text"] = "Disconnect"
        self.status = "Connecting..."
        threading.Thread(target=self.run, args=(host, port, pin, self.stop_event), daemon=True).start()

    def run(self, host, port, pin, stop):
        cam, cam_status = open_virtual_camera()
        try:
            while not stop.is_set():
                try:
                    for jpeg in receiver.frames(host, pin, port):
                        if stop.is_set():
                            break
                        img = prepare(jpeg, self.rotate, self.mirror)
                        if cam:
                            cam.send(np.asarray(img))
                        self.latest = img
                        self.status = cam_status
                    if not stop.is_set():
                        self.status = "Phone stopped sending. Reconnecting..."
                except receiver.PinError as e:
                    # Do not retry: repeated wrong PINs lock the phone.
                    self.status = str(e) + " Press Disconnect and try again."
                    return
                except Exception as e:
                    if not stop.is_set():
                        self.status = "Not connected (%s). Retrying..." % e
                stop.wait(2)
        finally:
            if cam:
                cam.close()

    def tick(self):
        self.view.delete("all")
        if self.latest is not None and self.stop_event:
            self.photo = ImageTk.PhotoImage(self.latest.resize((640, 360)))
            self.view.create_image(0, 0, image=self.photo, anchor="nw")
        self.label["text"] = self.status
        self.root.after(50, self.tick)

    def close(self):
        if self.stop_event:
            self.stop_event.set()
        self.root.after(200, self.root.destroy)


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        # Used by the build to prove the packaged app can open the installed camera.
        cam = open_virtual_camera()[0]
        if cam:
            cam.close()
        sys.exit(0 if cam else 1)
    window = tk.Tk()
    App(window)
    window.mainloop()
