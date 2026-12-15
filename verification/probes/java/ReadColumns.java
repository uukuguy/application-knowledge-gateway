package fixture.probe;

import com.alibaba.fastjson.JSONObject;
import dcloud.bigdata.measure.DevMeasureHis;
import dcloud.bigdata.measure.MeasDataRequest;
import goas.Analysis;
import goas.BusReader;
import goas.Repository;

/** Two fixed synthetic responses. No files, arguments, class names or live transport. */
public final class ReadColumns implements DevMeasureHis {
    private final String response;
    private int reads;

    private ReadColumns(String data) { response = data; }

    public JSONObject AclineDevMeasure(MeasDataRequest request) {
        if (!"lines".equals(request.getDataSourceId())) throw new AssertionError();
        reads++;
        JSONObject result = new JSONObject();
        result.put("rows", response);
        return result;
    }
    public JSONObject GeneratorDevMeasure(MeasDataRequest r) { throw new AssertionError(); }
    public JSONObject DclineDevMeasure(MeasDataRequest r) { throw new AssertionError(); }
    public JSONObject PwrgridMeasure(MeasDataRequest r) { throw new AssertionError(); }

    private static void observe(String data) {
        ReadColumns source = new ReadColumns(data);
        Repository reader = new Repository(new BusReader(source));
        for (String[] row : reader.lines()) System.out.println(String.join("\t", row));
        Analysis application = new Analysis(reader);
        for (int criterion : new int[]{110, 220, 500, 330}) {
            System.out.println("=\t" + criterion + "\t" + application.circuits(criterion));
        }
        if (source.reads != 5) throw new AssertionError();
        System.out.println("---");
    }

    public static void main(String[] args) {
        if (args.length != 0) throw new IllegalArgumentException();
        observe("Q3,110,55;Q1,220,33;Q2,110,44;Q3,110,55;Q4,220,66");
        observe("Q7,500,99;Q5,110,77;Q6,220,88;Q5,110,77;Q8,220,11");
    }
}
