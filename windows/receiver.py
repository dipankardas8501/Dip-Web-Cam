"""Network side of Dip Web Cam: find phones and read their video."""
import http.client
import re
import secrets
import socket
import threading
import time

HTTP_PORT = 8088
DISCOVERY_PORT = 8089
MAX_FRAME = 8 * 1024 * 1024
PAIR_PORT = 8090


class PinError(Exception):
    pass


def local_ips():
    try:
        found = socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        return []
    return [ip for ip in found if not ip.startswith(("127.", "169.254."))]


class PairServer:
    """Waits for a phone that scanned our QR code. `result` becomes (phone_ip, pin)."""

    def __init__(self, port=PAIR_PORT):
        self.token = secrets.token_hex(8)
        self.result = None
        self.sock = socket.socket()
        self.sock.bind(("", port))
        self.sock.listen()
        self.sock.settimeout(0.5)
        self.port = self.sock.getsockname()[1]
        self.closed = False
        threading.Thread(target=self._run, daemon=True).start()

    def qr_text(self, ips):
        return "DIPCAM1|%s|%d|%s" % (",".join(ips), self.port, self.token)

    def _run(self):
        while not self.closed and not self.result:
            try:
                conn, (ip, _) = self.sock.accept()
                with conn:
                    conn.settimeout(2)
                    parts = conn.makefile("rb").readline(100).decode("ascii").split()
                    if (len(parts) == 3 and parts[:2] == ["PAIR", self.token]
                            and re.fullmatch(r"\d{6}", parts[2])):
                        conn.sendall(b"OK\n")
                        self.result = (ip, parts[2])
            except (OSError, UnicodeError):
                pass
        self.sock.close()

    def close(self):
        self.closed = True


def explain(error):
    """Turn a network error into something the user can act on."""
    if isinstance(error, ConnectionRefusedError):
        return "The phone refused. Open the app on the phone and keep it on screen."
    if isinstance(error, (socket.timeout, TimeoutError)):
        return "No answer. Check both are on the same hotspot or Wi-Fi, or press USB."
    return "%s" % error


def parse_pasted(text):
    """Pick an IPv4 address and a 6-digit PIN out of pasted text. Either may be None."""
    ip = re.search(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", text)
    pin = re.search(r"(?<![\d.])\d{6}(?![\d.])", text)
    return (ip and ip.group()), (pin and pin.group())


def subnet_targets(addr):
    """Every other address in the adapter's /24 network."""
    if not addr or addr.startswith(("127.", "169.254.")):
        return []
    base = addr.rsplit(".", 1)[0]
    return ["%s.%d" % (base, i) for i in range(1, 255) if "%s.%d" % (base, i) != addr]


def discover(timeout=1.5, targets=None):
    """Return [(name, ip, port)] for phones that answer on the local network."""
    try:
        local = socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        local = []
    socks = []
    # One socket per network adapter, so VPN or virtual adapters do not swallow the broadcast.
    for addr in set(local) | {""}:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.bind((addr, 0))
            s.settimeout(0.05)
        except OSError:
            s.close()
            continue
        # Broadcast, then ask each address directly: hotspots and firewalls often drop broadcasts.
        for t in targets or ["255.255.255.255"] + subnet_targets(addr):
            try:
                s.sendto(b"DIPCAM_DISCOVER", (t, DISCOVERY_PORT))
            except OSError:
                pass
        socks.append(s)
    found = {}
    end = time.time() + timeout
    while socks and time.time() < end:
        for s in socks:
            try:
                data, (ip, _) = s.recvfrom(256)
                tag, name, port = data.decode("utf-8").split("|")
                if tag == "DIPCAM":
                    found[ip] = (name, ip, int(port))
            except (OSError, ValueError):
                pass
    for s in socks:
        s.close()
    return list(found.values())


def audio(host, pin, port=HTTP_PORT, timeout=8):
    """Yield 16 kHz mono 16-bit sound from the phone's microphone."""
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET", "/audio?pin=" + pin)
        res = conn.getresponse()
        if res.status != 200:
            raise ConnectionError("Phone refused audio (%d)." % res.status)
        while True:
            data = res.read(640)
            if not data:
                return
            yield data
    finally:
        conn.close()


def frames(host, pin, port=HTTP_PORT, timeout=8):
    """Yield JPEG frames from the phone until the connection ends."""
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET", "/video?pin=" + pin)
        res = conn.getresponse()
        if res.status == 403:
            raise PinError("Wrong PIN. Check the PIN shown on the phone.")
        if res.status == 429:
            raise PinError("Too many wrong PINs. Wait 30 seconds.")
        if res.status != 200:
            raise ConnectionError("Phone refused the connection (%d)." % res.status)
        while True:
            length = None
            while True:
                line = res.readline(1024)
                if not line:
                    return
                line = line.strip()
                if line.lower().startswith(b"content-length:"):
                    length = int(line.split(b":")[1])
                elif not line and length is not None:
                    break
            if not 0 < length <= MAX_FRAME:
                raise ConnectionError("Bad frame size.")
            data = res.read(length)
            if len(data) < length:
                return
            yield data
    finally:
        conn.close()
