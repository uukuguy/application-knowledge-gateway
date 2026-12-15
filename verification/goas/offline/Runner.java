package fixture;
import goas.*;
import dcloud.bigdata.measure.*;
import com.alibaba.fastjson.JSONObject;
import java.io.*;
import java.lang.reflect.Proxy;
import java.util.Properties;

public final class Runner {
    static class Local implements DevMeasureHis {
        final Properties data = new Properties();
        JSONObject read(String key) {
            JSONObject result = new JSONObject();
            if (!data.containsKey(key)) throw new IllegalArgumentException(key);
            result.put("rows", data.getProperty(key));
            return result;
        }
        public JSONObject PwrgridMeasure(MeasDataRequest r) { return read(r.getDataSourceId()); }
        public JSONObject AclineDevMeasure(MeasDataRequest r) { return read("lines"); }
        public JSONObject GeneratorDevMeasure(MeasDataRequest r) { return read("units"); }
        public JSONObject DclineDevMeasure(MeasDataRequest r) { return read("dc"); }
    }

    public static void main(String[] args) throws Exception {
        Local local = new Local();
        for (int i = 4; i < args.length; i++)
            try (InputStream in = new FileInputStream(args[i])) { local.data.load(in); }
        DevMeasureHis proxy = (DevMeasureHis) Proxy.newProxyInstance(Runner.class.getClassLoader(),
                new Class<?>[]{DevMeasureHis.class}, (p, method, params) -> method.invoke(local, params));
        Analysis service = new Analysis(new Repository(new BusReader(proxy)));
        new Report(service).print(Integer.parseInt(args[0]), Integer.parseInt(args[1]), args[2], args[3]);
    }
}
