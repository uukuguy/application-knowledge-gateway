package dcloud.bigdata.measure;
import com.alibaba.fastjson.JSONObject;

// Synthetic subset for offline execution only.
public interface DevMeasureHis {
    JSONObject AclineDevMeasure(MeasDataRequest request);
    JSONObject GeneratorDevMeasure(MeasDataRequest request);
    JSONObject PwrgridMeasure(MeasDataRequest request);
    JSONObject DclineDevMeasure(MeasDataRequest request);
}
