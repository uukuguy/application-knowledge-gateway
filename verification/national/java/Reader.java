package pulse;
import dcloud.bigdata.measure.DevMeasureHis;
import dcloud.bigdata.measure.MeasDataRequest;

// The experiment adapter projects the selected MCP window onto a compact frame.
// The SDK does not specify this frame or any of the experimental thresholds.
public final class Reader {
    private final DevMeasureHis bus;
    private final MeasDataRequest request;
    public Reader(DevMeasureHis bus, MeasDataRequest request) {
        this.bus = bus;
        this.request = request;
    }
    public String sample() {
        request.setMeasType("00002001");
        return (String) bus.GeneratorDevMeasure(request).get("frame");
    }
}
