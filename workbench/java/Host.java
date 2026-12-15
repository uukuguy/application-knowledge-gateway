package akg.bridge;

import java.io.*;
import java.util.*;
import java.nio.charset.StandardCharsets;

/** BusBinding is supplied and authorized by the deployment, never the MCP caller. */
public final class Host {
    static String json(Object value) {
        if (value == null) return "null";
        if (value instanceof String) {
            StringBuilder s = new StringBuilder("\"");
            for (char c : ((String)value).toCharArray()) {
                if (c < 32 || c >= 127 || c == '"' || c == '\\')
                    s.append(String.format("\\u%04x", (int)c));
                else s.append(c);
            }
            return s.append('"').toString();
        }
        if (value instanceof Integer || value instanceof Boolean ||
            (value instanceof Double && Double.isFinite((Double)value))) return value.toString();
        if (value instanceof Set<?>) {
            StringJoiner out = new StringJoiner(",", "[", "]");
            for (Object item : (Set<?>)value) out.add(json(item));
            return out.toString();
        }
        if (value instanceof Map<?,?>) {
            StringJoiner out = new StringJoiner(",", "{", "}");
            for (Map.Entry<?,?> entry : ((Map<?,?>)value).entrySet()) {
                if (!(entry.getKey() instanceof String)) throw new IllegalArgumentException();
                out.add(json(entry.getKey()) + ":" + json(entry.getValue()));
            }
            return out.toString();
        }
        throw new IllegalArgumentException("unsupported result type");
    }

    public static void main(String[] ignored) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.US_ASCII));
        List<String> args = new ArrayList<>();
        String line;
        while ((line = in.readLine()) != null)
            args.add(new String(Base64.getDecoder().decode(line), StandardCharsets.UTF_8));
        Object result = Selected.invoke(BusBinding.open(), args.toArray(new String[0]));
        System.out.println(json(result));
    }
}
