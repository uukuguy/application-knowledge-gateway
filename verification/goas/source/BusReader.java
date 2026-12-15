package goas;
import dcloud.bigdata.measure.*;

public final class BusReader {
    private final DevMeasureHis bus;
    public BusReader(DevMeasureHis bus) { this.bus = bus; }

    private MeasDataRequest request(String key) {
        MeasDataRequest request = new MeasDataRequest();
        request.setDataSourceId(key);
        return request;
    }

    public String grid(String key) {
        return (String) bus.PwrgridMeasure(request(key)).get("rows");
    }
    public String lines() {
        return (String) bus.AclineDevMeasure(request("lines")).get("rows");
    }
    public String units() {
        return (String) bus.GeneratorDevMeasure(request("units")).get("rows");
    }
    public String dc() {
        return (String) bus.DclineDevMeasure(request("dc")).get("rows");
    }
    public String grid(int ignored) { return "DevMeasureHis.PwrgridMeasure"; }
}
