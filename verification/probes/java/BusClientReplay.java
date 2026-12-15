import com.sgai.busaccess.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;

/** Standalone consumer, compiled with the released client JAR only. */
public final class BusClientReplay {
    public static void main(String[] args) throws Exception {
        OperationDescriptor op = OperationDescriptor.fromFile(Paths.get(args[0]));
        BufferedReader input = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        boolean mock = args.length == 3;
        BusAccessClient client = mock
            ? BusAccessClient.remote("http://127.0.0.1:" + Integer.parseInt(args[2]), input.readLine(), op)
            : BusAccessClient.replay(Paths.get(args[1]), op);
        String delegation = mock ? input.readLine() : "offline";
        String line;
        int n = 0;
        while ((line = input.readLine()) != null) {
            Map<String,Object> params = JsonCodec.parseObject(line);
            Map<String,Object> output = new LinkedHashMap<>();
            output.put("wire", op.buildWireRequest(params));
            try {
                BusAccessResponse r = client.invoke("akg-java-" + (++n), "akg-check", delegation, 5000L, params);
                output.put("mode", r.getExecutionMode());
                output.put("operation_revision", r.getOperationRevision());
                output.put("source_calls", r.getUsage().get("source_calls"));
                output.put("source_status", r.getSourceStatus());
                output.put("completeness", r.getCompleteness());
                output.put("payload", r.getPayload().toWireJson());
            } catch (BusAccessException e) {
                output.put("category", e.getCategory());
                output.put("code", e.getCode());
                output.put("source_code", e.getSourceCode());
                output.put("retryable", e.isRetryable());
            }
            System.out.println(JsonCodec.toJson(output));
        }
    }
}
