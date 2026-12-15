package variation;

import com.alibaba.fastjson.JSONObject;
import dcloud.bigdata.measure.DevMeasureHis;
import dcloud.bigdata.measure.MeasDataRequest;
import goas.BusReader;
import goas.Repository;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;

/** Runs only the fixed synthetic cases supplied by the separate regression harness. */
public final class VariantOracle implements DevMeasureHis {
    private final String rows;
    private VariantOracle(String rows) { this.rows = rows; }
    public JSONObject AclineDevMeasure(MeasDataRequest request) {
        if (!"lines".equals(request.getDataSourceId())) throw new AssertionError();
        JSONObject result = new JSONObject();
        result.put("rows", rows);
        return result;
    }
    public JSONObject GeneratorDevMeasure(MeasDataRequest request) { throw new AssertionError(); }
    public JSONObject PwrgridMeasure(MeasDataRequest request) { throw new AssertionError(); }
    public JSONObject DclineDevMeasure(MeasDataRequest request) { throw new AssertionError(); }

    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        String line;
        while ((line = in.readLine()) != null) {
            String[] pair = line.split("\t", -1);
            Repository source = new Repository(new BusReader(new VariantOracle(pair[1])));
            int x = Integer.parseInt(pair[0]);
            if (args.length == 0) {
                VariantFilters app = new VariantFilters(source);
                System.out.println(String.join("\t", app.a(x), app.b(x), app.circuits(x), app.c(x), app.d(x), app.e(x)));
            } else if (args.length == 1 && "selected-stream".equals(args[0])) {
                VariantFilters app = new VariantFilters(source);
                System.out.println(app.a(x) + "\t" + app.b(x));
            } else if (args.length == 1 && "selected-loop".equals(args[0])) {
                LoopFilters app = new LoopFilters(source);
                System.out.println(String.join(",", app.a(x)) + "\t" + String.join(",", app.b(x)));
            } else if (args.length == 1 && "loop".equals(args[0])) {
                LoopFilters app = new LoopFilters(source);
                System.out.println(String.join("\t", String.join(",", app.a(x)), String.join(",", app.b(x)),
                        String.join(",", app.c(x)), String.join(",", app.d(x)), String.join(",", app.e(x)),
                        String.join(",", app.f(x)), String.join(",", app.g(x)), String.join(",", app.h(x))));
            } else {
                throw new AssertionError();
            }
        }
    }
}
