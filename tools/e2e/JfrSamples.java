import java.nio.file.Path;
import java.util.StringJoiner;
import jdk.jfr.consumer.RecordedEvent;
import jdk.jfr.consumer.RecordedFrame;
import jdk.jfr.consumer.RecordingFile;

/** Prints one line for each CPU sample of a flight recording: epoch ms, thread name and the stack, top frame first.
 *  Run as a single source file by flight_profile.py: `jfr print` writes hundreds of MB for the same recording. */
public final class JfrSamples {
    public static void main(String[] args) throws Exception {
        StringBuilder out = new StringBuilder();
        try (RecordingFile file = new RecordingFile(Path.of(args[0]))) {
            while (file.hasMoreEvents()) {
                RecordedEvent event = file.readEvent();
                String type = event.getEventType().getName();
                if (!type.equals("jdk.ExecutionSample") && !type.equals("jdk.NativeMethodSample")) {
                    continue;
                }
                if (event.getStackTrace() == null || event.getThread("sampledThread") == null) {
                    continue;
                }
                StringJoiner stack = new StringJoiner("|");
                for (RecordedFrame frame : event.getStackTrace().getFrames()) {
                    stack.add(frame.getMethod().getType().getName() + "." + frame.getMethod().getName());
                }
                out.append(event.getStartTime().toEpochMilli()).append('\t')
                        .append(event.getThread("sampledThread").getJavaName()).append('\t').append(stack).append('\n');
                if (out.length() > 1 << 20) {
                    System.out.print(out);
                    out.setLength(0);
                }
            }
        }
        System.out.print(out);
    }
}
