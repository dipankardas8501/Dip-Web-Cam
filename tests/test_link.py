"""End to end: the PC receiver against the Android app's real server code. Needs a JDK."""
import io, os, subprocess, sys, tempfile, time, unittest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "windows"))
import receiver
import usblink


class LinkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        jpg = os.path.join(cls.tmp.name, "f.jpg")
        Image.new("RGB", (640, 480), "red").save(jpg)
        with open(jpg, "rb") as f:
            cls.jpeg = f.read()
        subprocess.run(["javac", "-d", cls.tmp.name,
                        os.path.join(ROOT, "android/app/src/main/java/com/dip/webcam/StreamServer.java"),
                        os.path.join(ROOT, "tests/FakePhone.java")], check=True)
        cls.proc = subprocess.Popen(["java", "-cp", cls.tmp.name, "FakePhone", jpg])
        time.sleep(1.5)

    @classmethod
    def tearDownClass(cls):
        cls.proc.kill()
        cls.proc.wait()
        cls.tmp.cleanup()

    def test_1_discovery(self):
        found = receiver.discover(targets=("127.0.0.1",))
        self.assertTrue(any(n == "Fake Phone" and p == 8088 for n, _, p in found), found)

    def test_2_frames(self):
        stream = receiver.frames("127.0.0.1", "123456")
        for _ in range(30):
            self.assertEqual(next(stream), self.jpeg)
        stream.close()

    def test_2b_audio(self):
        chunk = next(receiver.audio("127.0.0.1", "123456"))
        self.assertEqual(chunk, b"\x07" * len(chunk))

    def test_2c_phone_watches_phone(self):
        subprocess.run(["javac", "-d", self.tmp.name, "-cp", self.tmp.name,
                        os.path.join(ROOT, "android/app/src/main/java/com/dip/webcam/Viewer.java"),
                        os.path.join(ROOT, "tests/ViewClient.java")], check=True)
        subprocess.run(["java", "-cp", self.tmp.name, "com.dip.webcam.ViewClient",
                        os.path.join(self.tmp.name, "f.jpg")], check=True, timeout=30)

    def test_3_wrong_pin_then_lockout(self):
        for _ in range(5):
            with self.assertRaisesRegex(receiver.PinError, "Wrong PIN"):
                next(receiver.frames("127.0.0.1", "000000"))
        with self.assertRaisesRegex(receiver.PinError, "Too many"):
            next(receiver.frames("127.0.0.1", "123456"))
class PairTest(unittest.TestCase):
    def test_phone_code_pairs_with_pc(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["javac", "-d", tmp,
                            os.path.join(ROOT, "android/app/src/main/java/com/dip/webcam/Pairing.java"),
                            os.path.join(ROOT, "tests/PairClient.java")], check=True)
            server = receiver.PairServer(port=0)

            def send(token):
                return subprocess.run(["java", "-cp", tmp, "com.dip.webcam.PairClient",
                                       str(server.port), token, "012345"]).returncode

            self.assertEqual(send("0" * 16), 1)
            self.assertIsNone(server.result)
            self.assertEqual(send(server.token), 0)
            time.sleep(0.2)
            self.assertEqual(server.result, ("127.0.0.1", "012345"))
            server.close()


class HelperTest(unittest.TestCase):
    def test_usb_devices(self):
        out = "List of devices attached\nABC\tdevice\nemulator-5554\tdevice\nXY\tunauthorized\n\n"
        self.assertEqual(usblink.usb_devices(out), [("ABC", "device"), ("XY", "unauthorized")])

    def test_paste(self):
        self.assertEqual(receiver.parse_pasted("IP: 192.168.43.1 PIN: 012345"), ("192.168.43.1", "012345"))
        self.assertEqual(receiver.parse_pasted("192.168.43.1"), ("192.168.43.1", None))
        self.assertEqual(receiver.parse_pasted("012345"), (None, "012345"))
        self.assertEqual(receiver.parse_pasted("hello"), (None, None))

    def test_subnet(self):
        t = receiver.subnet_targets("192.168.43.20")
        self.assertEqual(len(t), 253)
        self.assertIn("192.168.43.1", t)
        self.assertEqual(receiver.subnet_targets("127.0.0.1"), [])


if __name__ == "__main__":
    unittest.main()
