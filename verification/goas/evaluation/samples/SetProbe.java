package fixture;

import goas.Analysis;
import goas.BusReader;
import goas.Repository;
import java.io.FileInputStream;
import java.io.InputStream;

// Isolated comparison only. Neither this harness nor Runner is part of the five input JARs.
public final class SetProbe {
    public static void main(String[] args) throws Exception {
        Runner.Local local = new Runner.Local();
        try (InputStream in = new FileInputStream(args[0])) { local.data.load(in); }
        Analysis service = new Analysis(new Repository(new BusReader(local)));
        for (int i = 1; i < args.length; i += 3) {
            try {
                System.out.println(String.join(",", service.channels(
                    Integer.parseInt(args[i]), args[i + 1], args[i + 2])));
            } catch (NumberFormatException badNumber) {
                System.out.println("<number>");
            } catch (ArrayIndexOutOfBoundsException badIndex) {
                System.out.println("<index>");
            }
        }
    }
}
