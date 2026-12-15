package variation;

import goas.Repository;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Synthetic caller used only to challenge equivalence across programming styles. */
public final class LoopFilters {
    private final Repository input;
    public LoopFilters(Repository input) { this.input = input; }

    public List<String> a(int x) {
        List<String> result = new ArrayList<>();
        for (String[] r : input.lines())
            if (Integer.parseInt(r[1]) == x) result.add(r[0]);
        return result;
    }

    public List<String> b(int x) {
        List<String> result = new ArrayList<>();
        for (String[] r : input.lines())
            if (x == Integer.parseInt(r[1])) result.add(r[0]);
        return result;
    }

    public List<String> c(int x) {
        List<String> result = new ArrayList<>();
        for (String[] r : input.lines())
            if (x <= Integer.parseInt(r[1])) result.add(r[0]);
        return result;
    }

    public List<String> d(int x) {
        List<String> result = new ArrayList<>();
        for (String[] r : input.lines())
            if (Integer.parseInt(r[2]) == x) result.add(r[0]);
        return result;
    }

    public List<String> e(int x) {
        List<String> result = new ArrayList<>();
        for (String[] r : input.lines())
            if (Integer.parseInt(r[1]) == x) result.add(r[3]);
        return result;
    }

    public List<String> f(int x) {
        List<String> result = new ArrayList<>();
        for (String[] r : input.lines())
            if (Integer.parseInt(r[1]) == x && !result.contains(r[0])) result.add(r[0]);
        return result;
    }

    public List<String> g(int x) {
        List<String> result = new ArrayList<>();
        for (String[] r : input.lines())
            if (Integer.parseInt(r[1]) == x) {
                result.add(r[0]);
                break;
            }
        return result;
    }

    public List<String> h(int x) {
        List<String> result = new ArrayList<>();
        for (String[] r : input.lines())
            if (Integer.parseInt(r[1]) == x) result.add(r[0]);
        Collections.sort(result);
        return result;
    }
}
