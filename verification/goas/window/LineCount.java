package goas;

import java.util.*;

/** Synthetic observation only. Includes duplicates, right endpoint and null-valued points. */
public final class LineCount {
    private LineCount() {}
    public static int returned(String id, Map<?, ?> records) {
        if (id == null || id.isEmpty() || records.size() != 1)
            throw new IllegalArgumentException("ambiguous response");
        Map.Entry<?, ?> entry = records.entrySet().iterator().next();
        if (!(entry.getKey() instanceof Map)
                || !id.equals(((Map<?, ?>) entry.getKey()).get("sgDevId"))
                || !(entry.getValue() instanceof List))
            throw new IllegalArgumentException("missing or different object");
        return ((List<?>) entry.getValue()).size();
    }
}
