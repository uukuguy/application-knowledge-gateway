package akg.bridge;

import com.alibaba.fastjson.JSONObject;
import dcloud.bigdata.measure.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;

/** Only the isolated verification process supplies this synthetic SDK implementation. */
public final class BusBinding implements DevMeasureHis {
    private final Properties rows = new Properties();

    public static DevMeasureHis open() throws IOException {
        BusBinding bus = new BusBinding();
        try (InputStream input = Files.newInputStream(Paths.get("sample.properties"))) {
            bus.rows.load(input);
        }
        return bus;
    }

    private JSONObject read(String method, MeasDataRequest request) {
        String key = request.getDataSourceId();
        String value = rows.getProperty(key);
        try {
            Files.write(Paths.get("calls.txt"), Collections.singletonList(method + "\t" + key + "\t" + value),
                        StandardOpenOption.CREATE, StandardOpenOption.APPEND);
        } catch (IOException error) { throw new UncheckedIOException(error); }
        if (value == null) throw new IllegalArgumentException();
        JSONObject response = new JSONObject();
        response.put("rows", value);
        return response;
    }

    public JSONObject PwrgridMeasure(MeasDataRequest r) { return read("PwrgridMeasure", r); }
    public JSONObject AclineDevMeasure(MeasDataRequest r) { return read("AclineDevMeasure", r); }
    public JSONObject GeneratorDevMeasure(MeasDataRequest r) { return read("GeneratorDevMeasure", r); }
    public JSONObject DclineDevMeasure(MeasDataRequest r) { return read("DclineDevMeasure", r); }
}
