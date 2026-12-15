package trial;

import java.util.*;
import java.lang.reflect.Proxy;
import java.io.*;
import com.alibaba.fastjson.JSONObject;
import dcloud.bigdata.measure.*;
import goas.*;

/** Test-only SDK proxy. No service initialization, no network. */
public final class Reference {
    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        String id = in.readLine(), metric = in.readLine(), source = in.readLine();
        long start = Long.parseLong(in.readLine()), end = Long.parseLong(in.readLine());
        int type = Integer.parseInt(in.readLine()), interval = Integer.parseInt(in.readLine());
        int step = Integer.parseInt(in.readLine());
        String actual = in.readLine();
        int length = Integer.parseInt(in.readLine());
        int[] calls = {0};
        DevMeasureHis bus = (DevMeasureHis) Proxy.newProxyInstance(
            DevMeasureHis.class.getClassLoader(), new Class<?>[]{DevMeasureHis.class}, (proxy, m, a) -> {
                MeasDataRequest q = (MeasDataRequest) a[0];
                if (++calls[0] != 1 || !"AclineDevMeasure".equals(m.getName())
                        || q.getIds().size() != 1 || !id.equals(q.getIds().get(0).getSgDevId())
                        || !metric.equals(q.getMeasType()) || !source.equals(q.getDataSourceId())
                        || start != q.getStartTime().getTime() || end != q.getEndTime().getTime()
                        || type != q.getDataType() || interval != q.getInterval() || step != q.getTimeSpace())
                    throw new AssertionError("request changed");
                JSONObject response = new JSONObject();
                response.put("code", 200);
                response.put("result", Collections.singletonMap(Collections.singletonMap("sgDevId", actual),
                    Collections.nCopies(length, Collections.emptyMap())));
                return response;
            });
        LineReport report = new LineReport(new LineAnalysis(new LineRepository(new LineReader(bus))));
        int result = report.window(id, metric, source, start, end, type, interval, step);
        if (calls[0] != 1) throw new AssertionError();
        System.out.println(result);
    }
}
