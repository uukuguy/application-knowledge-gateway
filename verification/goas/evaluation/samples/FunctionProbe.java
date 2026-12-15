package fixture;

import goas.Analysis;
import goas.BusReader;
import goas.Repository;
import java.util.Map;
import java.util.StringJoiner;
import java.util.function.Supplier;

// Fixed synthetic fixture only. No target path, class name or source text is accepted.
public final class FunctionProbe {
    private static void result(Supplier<String> read) {
        try {
            System.out.println(read.get());
        } catch (NumberFormatException e) {
            System.out.println("<number>");
        } catch (ArrayIndexOutOfBoundsException e) {
            System.out.println("<index>");
        }
    }

    public static void main(String[] args) {
        for (int i = 0; i < args.length; i += 4) {
            Runner.Local local = new Runner.Local();
            local.data.setProperty("stations", args[i]);
            local.data.setProperty("lines", args[i+1]);
            local.data.setProperty("loads", args[i+2]);
            int level = Integer.parseInt(args[i+3]);
            Analysis service = new Analysis(new Repository(new BusReader(local)));
            result(service::stations);
            result(() -> service.circuits(level));
            result(() -> {
                StringJoiner values = new StringJoiner(",");
                for (Map.Entry<String,Double> entry : service.demand().entrySet()) {
                    values.add(entry.getKey() + "=" + Long.toHexString(Double.doubleToLongBits(entry.getValue())));
                }
                return values.toString();
            });
        }
    }
}
