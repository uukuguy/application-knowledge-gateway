package trial;

import java.util.*;
import java.nio.file.Paths;
import java.io.*;
import com.sgai.busaccess.*;
import goas.LineCount;

/** Isolated P10 consumer. Input is a recorded typed payload, never a user-selected path. */
public final class Standalone {
    static List<?> entries(Object value) {
        Map<?,?> m = (Map<?,?>) value;
        if (!"typed_map_entries".equals(m.get("type"))) throw new IllegalArgumentException();
        return (List<?>) m.get("entries");
    }
    static Object field(Object object, String name) {
        Object value = null;
        int count = 0;
        for (Object item : entries(object)) {
            Map<?,?> e = (Map<?,?>) item;
            if (name.equals(e.get("key"))) { count++; value = e.get("value"); }
        }
        if (count != 1) throw new IllegalArgumentException();
        return value;
    }
    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        Map<String,Object> params = JsonCodec.parseObject(in.readLine());
        String id = (String) params.get("sg_dev_id");
        OperationDescriptor op = OperationDescriptor.fromFile(Paths.get("descriptor.json"));
        boolean mock = args.length == 1 && "--mock".equals(args[0]);
        BusAccessResponse response;
        if (mock) {
            int port = Integer.parseInt(in.readLine());
            BusAccessClient client = BusAccessClient.remote("http://127.0.0.1:" + port, in.readLine(), op);
            response = client.invoke(in.readLine(), in.readLine(), in.readLine(),
                    Long.parseLong(in.readLine()), params);
        } else {
            BusAccessClient client = BusAccessClient.replay(Paths.get("store.json"), op);
            response = client.invoke("window-read", "goas-check", "offline", 5000L, params);
        }
        if (!(mock ? "remote" : "replay").equals(response.getExecutionMode())
                || !(mock ? "1" : "0").equals(response.getUsage().get("source_calls").toString()))
            throw new IllegalStateException();
        Object body = response.getPayload().toWireJson();
        Object code = field(body, "code");
        if (!"200".equals(code) && !(code instanceof Map
                && "int64".equals(((Map<?,?>)code).get("type")) && "200".equals(((Map<?,?>)code).get("value"))))
            throw new IllegalArgumentException();
        List<?> result = entries(field(body, "result"));
        if (result.size() != 1) throw new IllegalArgumentException();
        Map<?,?> e = (Map<?,?>) result.get(0);
        Object key = e.get("key");
        Object actual = key instanceof String ? JsonCodec.parseObject((String)key).get("sgDevId")
            : field(key, "sgDevId");
        int count = LineCount.returned(id, Collections.singletonMap(
            Collections.singletonMap("sgDevId", actual), e.get("value")));
        Map<String,Object> output = new LinkedHashMap<>();
        output.put("returned_records", count);
        output.put("completeness", response.getCompleteness());
        System.out.println(JsonCodec.toJson(output));
    }
}
