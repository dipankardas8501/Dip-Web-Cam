"""Dip Web Cam for Windows: shows the phone camera and feeds a virtual webcam."""
import io
import json
import os
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

import numpy as np
import qrcode
import sounddevice
from PIL import Image, ImageDraw, ImageOps, ImageTk

import receiver
import usblink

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


def placeholder():
    """What other apps see while no phone video is arriving."""
    img = Image.new("RGB", SIZE, (24, 28, 34))
    draw = ImageDraw.Draw(img)
    draw.text((640, 320), "Dip Web Cam", fill="white", font_size=72, anchor="mm")
    draw.text((640, 420), "Phone not connected", fill=(255, 190, 90), font_size=44, anchor="mm")
    return img


def cable_device():
    """Index of VB-CABLE's playback side, which apps then hear as a microphone."""
    for i, dev in enumerate(sounddevice.query_devices()):
        if dev["max_output_channels"] and "CABLE Input" in dev["name"]:
            return i
    return None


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
        self.quit = False
        self.cam_status = ""
        self.mic_status = ""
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

        bar2 = ttk.Frame(root, padding=(8, 0, 8, 8))
        bar2.pack(fill="x")
        ttk.Button(bar2, text="Connect by QR", command=self.show_qr).pack(side="left")
        self.usb_btn = ttk.Button(bar2, text="Connect by USB", command=self.connect_usb)
        self.usb_btn.pack(side="left", padx=8)

        self.mic = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar2, text="Phone microphone", variable=self.mic).pack(side="left", padx=8)
        ttk.Button(bar2, text="Get audio driver",
                   command=lambda: webbrowser.open("https://vb-audio.com/Cable/")).pack(side="left")

        self.view = tk.Canvas(root, width=640, height=360, bg="black", highlightthickness=0)
        self.view.pack()
        self.label = ttk.Label(root, padding=8, wraplength=620)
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

    def disconnect(self):
        if self.stop_event:
            self.toggle()

    def show_qr(self):
        ips = receiver.local_ips()
        if not ips:
            self.status = "This PC has no network. Join the phone's hotspot or Wi-Fi, or use USB."
            return
        try:
            server = receiver.PairServer()
        except OSError:
            self.status = "QR window is already open, or port 8090 is in use."
            return
        win = tk.Toplevel(self.root)
        win.title("Scan with Dip Web Cam")
        img = qrcode.make(server.qr_text(ips)).get_image().convert("RGB")
        photo = ImageTk.PhotoImage(img.resize((360, 360), Image.NEAREST))
        label = ttk.Label(win, image=photo)
        label.image = photo
        label.pack()
        ttk.Label(win, text="Open the phone app and point its camera here.", padding=8).pack()

        def close():
            server.close()
            win.destroy()

        def poll():
            if not win.winfo_exists():
                server.close()
                return
            if server.result:
                ip, pin = server.result
                close()
                self.disconnect()
                self.host.set(ip)
                self.pin.delete(0, "end")
                self.pin.insert(0, pin)
                self.toggle()
                return
            self.root.after(200, poll)

        win.protocol("WM_DELETE_WINDOW", close)
        poll()

    def connect_usb(self):
        adb = usblink.find_adb()
        if not adb and not messagebox.askokcancel(
                "USB connection",
                "USB needs Google's Android platform-tools (about 7 MB).\n\n"
                "Press OK to accept Google's terms and download it. The terms page will open."):
            return
        if not adb:
            webbrowser.open(usblink.TERMS)
        self.disconnect()
        self.usb_btn.state(["disabled"])
        self.status = "Setting up USB..."
        result = []

        def work():
            try:
                usblink.forward(adb or usblink.download_adb())
                result.append(None)
            except Exception as e:
                result.append(str(e))

        def done():
            if not result:
                self.root.after(100, done)
                return
            self.usb_btn.state(["!disabled"])
            if result[0]:
                self.status = result[0]
                return
            self.disconnect()
            self.host.set("127.0.0.1")
            if len(self.pin.get().strip()) == 6:
                self.toggle()
            else:
                self.status = "USB ready. Enter the phone's PIN and press Connect."

        threading.Thread(target=work, daemon=True).start()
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

    def feed_camera(self):
        """Owns the virtual camera while the app is open, so it never shows the driver's pattern."""
        cam, self.cam_status = open_virtual_camera()
        if not cam:
            self.status = self.cam_status
            return
        idle = np.asarray(placeholder())
        while not self.quit:
            img = self.latest
            cam.send(idle if img is None else np.asarray(img))
            time.sleep(1 / 30)
        cam.close()

    def play_audio(self, host, port, pin, stop, video_done):
        """Plays the phone's microphone into VB-CABLE while the box is ticked."""
        while not (stop.is_set() or video_done.is_set()):
            if not self.mic.get():
                self.mic_status = ""
                stop.wait(0.5)
                continue
            try:
                device = cable_device()
                if device is None:
                    self.mic_status = "Mic needs VB-CABLE: press Get audio driver, install, restart PC."
                    stop.wait(2)
                    continue
                with sounddevice.RawOutputStream(samplerate=16000, channels=1, dtype="int16",
                                                 device=device) as out:
                    for chunk in receiver.audio(host, pin, port):
                        if stop.is_set() or video_done.is_set() or not self.mic.get():
                            break
                        self.mic_status = "Mic: choose 'CABLE Output' in your app."
                        out.write(chunk[:len(chunk) // 2 * 2])
            except Exception as e:
                self.mic_status = "Mic not working (%s). Allow microphone on the phone." % e
                stop.wait(2)

    def run(self, host, port, pin, stop):
        while not stop.is_set():
            video_done = threading.Event()
            started = False
            try:
                for jpeg in receiver.frames(host, pin, port):
                    if stop.is_set():
                        break
                    self.latest = prepare(jpeg, self.rotate, self.mirror)
                    self.status = "Connected. " + self.cam_status
                    if not started:
                        started = True
                        threading.Thread(target=self.play_audio, daemon=True,
                                         args=(host, port, pin, stop, video_done)).start()
                if not stop.is_set():
                    self.status = "Phone stopped sending. Reconnecting..."
            except receiver.PinError as e:
                # Do not retry: repeated wrong PINs lock the phone.
                self.status = str(e) + " Press Disconnect and try again."
                return
            except Exception as e:
                if not stop.is_set():
                    self.status = "Not connected: %s Retrying..." % receiver.explain(e)
            finally:
                video_done.set()
                self.latest = None
            stop.wait(2)

    def tick(self):
        self.view.delete("all")
        if self.latest is not None and self.stop_event:
            self.photo = ImageTk.PhotoImage(self.latest.resize((640, 360)))
            self.view.create_image(0, 0, image=self.photo, anchor="nw")
        self.label["text"] = (self.status + "  " + self.mic_status).strip()
        self.root.after(50, self.tick)

    def close(self):
        if self.stop_event:
            self.stop_event.set()
        self.quit = True
        self.root.after(200, self.root.destroy)


if __name__ == "__main__":
    if "--usbcheck" in sys.argv:
        # Used by the build to prove the adb download works.
        sys.exit(usblink.run(usblink.find_adb() or usblink.download_adb(), "version").returncode)
    if "--selftest" in sys.argv:
        # Used by the build to prove the packaged app can open the installed camera.
        placeholder()
        sounddevice.query_devices()
        # Also build the window and the QR dialog; an error here fails the build.
        window = tk.Tk()
        app = App(window)
        app.show_qr()
        window.update()
        if not any(isinstance(w, tk.Toplevel) for w in window.winfo_children()):
            sys.exit(2)
        window.destroy()
        cam = open_virtual_camera()[0]
        if cam:
            cam.close()
        sys.exit(0 if cam else 1)
    window = tk.Tk()
    app = App(window)
    threading.Thread(target=app.feed_camera, daemon=True).start()
    window.mainloop()
