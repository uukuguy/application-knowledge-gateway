package goas;

import com.alibaba.fastjson.JSONObject;
import dcloud.bigdata.measure.*;
import java.util.*;

public final class LineReader {
    private final DevMeasureHis bus;
    public LineReader(DevMeasureHis bus) { this.bus = bus; }

    public JSONObject read(String id, String metric, String source, long start, long end,
                           int type, int interval, int step) {
        MeasDev device = new MeasDev();
        device.setSgDevId(id);
        MeasDataRequest q = new MeasDataRequest();
        q.setIds(new ArrayList<>(Collections.singletonList(device)));
        q.setMeasType(metric);
        q.setDataSourceId(source);
        q.setStartTime(new Date(start));
        q.setEndTime(new Date(end));
        q.setDataType(type);
        q.setInterval(interval);
        q.setTimeSpace(step);
        return bus.AclineDevMeasure(q);
    }
}
