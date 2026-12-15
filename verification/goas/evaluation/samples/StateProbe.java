package fixture;

import goas.Analysis;
import goas.BusReader;
import goas.Repository;
import java.util.function.Supplier;

// Only the fixed synthetic application is compiled into this reference exercise.
public final class StateProbe {
    private static void show(Supplier<Object> run) {
        try {
            System.out.println(run.get());
        } catch (NumberFormatException e) {
            System.out.println("<number>");
        } catch (ArrayIndexOutOfBoundsException e) {
            System.out.println("<index>");
        } catch (IllegalStateException e) {
            System.out.println("<guard>");
        } catch (NullPointerException e) {
            System.out.println("<null>");
        }
    }

    public static void main(String[] args) {
        String[] keys = {"units","lines","ratings","members","limit","energy","backup"};
        for (int i = 0; i < args.length; i += keys.length) {
            Runner.Local local = new Runner.Local();
            for (int j = 0; j < keys.length; j++) local.data.setProperty(keys[j], args[i+j]);
            Analysis service = new Analysis(new Repository(new BusReader(local)));
            show(service::status);
            show(service::heavy);
            show(service::flow);
            show(service::margin);
            show(service::balance);
            show(service::risk);
        }
    }
}
