package goas;

import java.util.*;

public final class LineRepository {
    private final LineReader reader;
    public LineRepository(LineReader reader) { this.reader = reader; }

    public Map<?, ?> records(String id, String metric, String source, long start, long end,
                             int type, int interval, int step) {
        Map<?, ?> body = reader.read(id, metric, source, start, end, type, interval, step);
        if (!Integer.valueOf(200).equals(body.get("code")) || !(body.get("result") instanceof Map))
            throw new IllegalStateException("no measurement response");
        return (Map<?, ?>) body.get("result");
    }
}
