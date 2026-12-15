package trial;

import com.alibaba.fastjson.JSONObject;
import dcloud.bigdata.measure.DevMeasureHis;
import dcloud.bigdata.measure.MeasDataRequest;
import goas.Analysis;
import goas.BusReader;
import goas.Repository;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.lang.reflect.Proxy;
import java.util.Map;

/** Transport only. Re-enter the unchanged GOAS service for each instant. */
public final class GoasBus {
    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        int[] calls = {0};
        DevMeasureHis bus = (DevMeasureHis) Proxy.newProxyInstance(
                GoasBus.class.getClassLoader(), new Class<?>[]{DevMeasureHis.class},
                (proxy, method, params) -> {
                    String key = ((MeasDataRequest) params[0]).getDataSourceId();
                    if (!"GeneratorDevMeasure".equals(method.getName()) || !"units".equals(key))
                        throw new IllegalArgumentException("unbound method or source");
                    if (calls[0]++ == 0) {
                        System.out.println(method.getName() + " " + key);
                        System.out.flush();
                    }
                    String row = in.readLine();
                    if (!"G1,,unknown".equals(row))
                        throw new IllegalArgumentException("no approved MW or quality mapping");
                    JSONObject response = new JSONObject();
                    response.put("rows", row);
                    return response;
                });
        Analysis app = new Analysis(new Repository(new BusReader(bus)));
        for (int i = 0; i < 10; i++) {
            Map<String,String> result = app.status();
            if (result.size() != 1 || !"UNKNOWN".equals(result.get("G1")))
                throw new IllegalStateException("unexpected quality branch");
        }
        if (calls[0] != 10)
            throw new IllegalStateException("unexpected window size");
        System.out.println("GOAS status: 10 UNKNOWN");
    }
}
