package fixture;

import goas.BusReader;
import goas.Repository;
import goas.advanced.Operations;
import dcloud.bigdata.measure.MeasDataRequest;
import com.alibaba.fastjson.JSONObject;
import java.io.*;

public final class AdvancedRunner {
    private static final class CountingBus extends Runner.Local {
        int limits;
        @Override public JSONObject PwrgridMeasure(MeasDataRequest request) {
            if ("limit".equals(request.getDataSourceId())) limits++;
            return super.PwrgridMeasure(request);
        }
    }

    public static void main(String[] args) throws Exception {
        CountingBus bus = new CountingBus();
        for (int i = 1; i < args.length; i++)
            try (InputStream in = new FileInputStream(args[i])) { bus.data.load(in); }
        new Operations(new Repository(new BusReader(bus)), Boolean.parseBoolean(args[0])).print();
        if (bus.limits != 1) throw new AssertionError("two requests must share one fetch");
    }
}
