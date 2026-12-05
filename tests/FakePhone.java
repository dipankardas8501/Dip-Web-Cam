import com.dip.webcam.StreamServer;
import java.nio.file.*;

/** Runs the real phone server on a PC, publishing one fixed JPEG. */
public class FakePhone {
    public static void main(String[] args) throws Exception {
        StreamServer s = new StreamServer("123456", "Fake|Phone");
        s.start();
        byte[] jpeg = Files.readAllBytes(Paths.get(args[0]));
        while (true) { s.publish(jpeg); Thread.sleep(33); }
    }
}
