package variation;

import goas.Repository;
import java.util.stream.Collectors;

/** Independent synthetic caller. No business names for the two equivalent implementations. */
public final class VariantFilters {
    private final Repository input;
    public VariantFilters(Repository input) { this.input = input; }

    public String a(int x) {
        return input.lines().stream().filter(r -> Integer.parseInt(r[1]) == x)
                .map(r -> r[0]).collect(Collectors.joining(","));
    }
    public String b(int x) {
        return input.lines().stream().filter(p -> Integer.parseInt(p[1]) == x)
                .map(p -> p[0]).collect(Collectors.joining(","));
    }
    public String circuits(int kv) {
        return input.lines().stream().filter(r -> Integer.parseInt(r[1]) >= kv)
                .map(r -> r[0]).collect(Collectors.joining(","));
    }
    public String c(int x) {
        return input.lines().stream().filter(r -> Integer.parseInt(r[2]) == x)
                .map(r -> r[0]).collect(Collectors.joining(","));
    }
    public String d(int x) {
        return input.lines().stream().filter(r -> Integer.parseInt(r[1]) == x)
                .map(r -> r[3]).collect(Collectors.joining(","));
    }
    public String e(int x) {
        return input.lines().stream().filter(r -> Integer.parseInt(r[1]) == x)
                .map(r -> r[0]).distinct().collect(Collectors.joining(","));
    }
}
