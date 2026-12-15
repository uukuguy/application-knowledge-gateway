package trial;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.util.*;
import java.lang.reflect.Proxy;
import com.alibaba.fastjson.JSONObject;
import dcloud.bigdata.measure.*;
import pulse.*;

// CLI harness only. The synthetic SDK response is a frame, not an assertion
// about the wire encoding. One window is shared across all entry points.
public final class Trial {
    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        boolean live = args.length == 1 && args[0].equals("live");
        DevMeasureHis bus = (DevMeasureHis) Proxy.newProxyInstance(
            DevMeasureHis.class.getClassLoader(), new Class<?>[]{DevMeasureHis.class},
            new java.lang.reflect.InvocationHandler() {
                JSONObject frame;
                public Object invoke(Object proxy, java.lang.reflect.Method m, Object[] params) throws Exception {
                    String metric = ((MeasDataRequest)params[0]).getMeasType();
                    if (!"GeneratorDevMeasure".equals(m.getName()) || !"00002001".equals(metric))
                        throw new IllegalArgumentException("unsupported read");
                    if (frame == null) {
                        if (live) {
                            System.out.println(m.getName() + " " + metric);
                            System.out.flush();
                        }
                        String[] input = in.readLine().split(",", -1);
                        if (input.length < 2 || (live && input.length != 10)) throw new IOException("window");
                        IntSummaryStatistics stats = Arrays.stream(input).mapToInt(Integer::parseInt).summaryStatistics();
                        String row = input[0] + "," + input[input.length-1] + "," + stats.getMin() + "," + stats.getMax();
                        frame = new JSONObject();
                        frame.put("frame", row);
                        if (!live) System.out.println(row);
                    }
                    return frame;
                }
            });
        new Panel(new Analysis(new Reader(bus, new MeasDataRequest()))).display();
    }
}
