"""USB connection through Google's adb tool, which forwards the phone's port to this PC."""
import io
import os
import shutil
import subprocess
import urllib.request
import zipfile

URL = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
TERMS = "https://developer.android.com/studio/terms"
HOME = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "DipWebCam")


def find_adb():
    own = os.path.join(HOME, "platform-tools", "adb.exe")
    return own if os.path.exists(own) else shutil.which("adb")


def download_adb():
    with urllib.request.urlopen(URL, timeout=60) as res:
        data = res.read()
    zipfile.ZipFile(io.BytesIO(data)).extractall(HOME)
    return find_adb()


def run(adb, *args):
    return subprocess.run([adb, *args], capture_output=True, text=True, timeout=30,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                          stdin=subprocess.DEVNULL)


def usb_devices(output):
    """[(serial, state)] from `adb devices`, leaving out emulators and Wi-Fi devices."""
    rows = [line.split() for line in output.splitlines()[1:]]
    return [(r[0], r[1]) for r in rows
            if len(r) >= 2 and not r[0].startswith("emulator-") and ":" not in r[0]]


def forward(adb, port=8088):
    """Make 127.0.0.1:port reach the phone. Raises RuntimeError with advice for the user."""
    devices = usb_devices(run(adb, "devices").stdout)
    ready = [serial for serial, state in devices if state == "device"]
    if not ready:
        if any(state == "unauthorized" for _, state in devices):
            raise RuntimeError("Unlock the phone, tap Allow on 'USB debugging', then press USB again.")
        raise RuntimeError("No phone on USB. Turn on USB debugging and check the cable.")
    res = run(adb, "-s", ready[0], "forward", "tcp:%d" % port, "tcp:%d" % port)
    if res.returncode:
        raise RuntimeError("USB setup failed: " + res.stderr.strip())
