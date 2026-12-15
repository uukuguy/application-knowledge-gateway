package demo;

// Synthetic S07 comparison exercise only. No deployed rules or services.
interface Port {
    String[] read(int index);
    String read(String key);
}

final class Lookup {
    static String[] row(Port port, int index) { return port.read(index); }
}

final class State {
    static String flag(Port port, String key) { return port.read(key); }
}

public final class Inventory {
    public String[] decide(Port port, int index, String day, String from, String to) {
        String[] row = Lookup.row(port, index);
        String state = State.flag(port, row[0]);
        String decision = "exclude";
        String reason;
        if (day.compareTo(row[4]) < 0 || day.compareTo(row[5]) >= 0) {
            reason = "demo_outside_window";
        } else if ("off".equals(state)) {
            reason = "demo_inactive";
        } else if (from.equals(row[2]) && to.equals(row[3])) {
            decision = "include";
            reason = "demo_forward";
        } else {
            reason = "demo_reverse";
        }
        return new String[] {row[0], row[1], row[2], row[3], state, row[4], row[5], decision, reason};
    }
}

// Run only this fixed, repository-owned fixture on its two complete synthetic rows.
final class Exercise implements Port {
    public String[] read(int index) {
        if (index == 0) return new String[] {"X1","line","A","B","2025-01-01","2027-01-01"};
        if (index == 1) return new String[] {"X2","line","B","A","2025-01-01","2027-01-01"};
        throw new AssertionError();
    }

    public String read(String key) {
        if ("X1".equals(key) || "X2".equals(key)) return "on";
        throw new AssertionError();
    }

    public static void main(String[] args) {
        Inventory app = new Inventory();
        Exercise port = new Exercise();
        for (int i = 0; i < 2; i++) {
            System.out.println(String.join("\t", app.decide(port, i, "2026-01-01", "A", "B")));
        }
    }
}
