"""Network side of Dip Web Cam: find phones and read their video."""
import http.client
import socket
import time

HTTP_PORT = 8088
DISCOVERY_PORT = 8089
MAX_FRAME = 8 * 1024 * 1024


class PinError(Exception):
    pass


def discover(timeout=1.5, targets=("255.255.255.255",)):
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
        for t in targets:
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
