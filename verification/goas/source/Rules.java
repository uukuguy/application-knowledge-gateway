package goas;
import java.util.*;

public final class Rules {
    public static Map<String,Integer> values(List<String[]> rows, int index) {
        Map<String,Integer> result = new LinkedHashMap<>();
        for (String[] row : rows) result.put(row[0], Integer.parseInt(row[index]));
        return result;
    }

    public static Set<String> active(List<String[]> history, int day, String from, String to) {
        Set<String> ids = new HashSet<>();
        for (String[] r : history)
            if (r[1].equals(from) && r[2].equals(to)
                    && Integer.parseInt(r[3]) <= day && day < Integer.parseInt(r[4]))
                ids.add(r[0]);
        return ids;
    }

    public static String classify(int margin, boolean heavy, int imbalance) {
        if (margin < 0) return "RED";
        if (heavy || Math.abs(imbalance) > 5) return "AMBER";
        return "GREEN";
    }
}
