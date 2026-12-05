"""Network side of Dip Web Cam: find phones and read their video."""
import http.client
import re
import socket
import time

HTTP_PORT = 8088
DISCOVERY_PORT = 8089
MAX_FRAME = 8 * 1024 * 1024


class PinError(Exception):
    pass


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
