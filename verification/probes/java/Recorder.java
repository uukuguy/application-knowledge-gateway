package fixture.probe;

import dcloud.bigdata.measure.DevMeasureHis;
import dcloud.bigdata.measure.MeasDataRequest;
import com.alibaba.fastjson.JSONObject;
import goas.Analysis;
import goas.BusReader;
import goas.Repository;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.util.*;

/** Child JVM. Only the fixture's own classes and interface stubs are on the class path. */
public final class Recorder {
    private static final MessageDigest HASH;
    private static byte[] salt;
    private static int remaining = 50000;
    static {
        try { HASH = MessageDigest.getInstance("SHA-256"); }
        catch (NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }

    private static String fingerprint(String text) {
        HASH.update(salt);
        return HexFormat.of().formatHex(HASH.digest(text.getBytes(StandardCharsets.UTF_8)));
    }

    public static void event(String s) {
        if (--remaining < 0) throw new IllegalStateException("event limit");
        System.out.println(s);
    }

    public static void number(int i) { value("integer", String.valueOf(i)); }

    private static void value(String type, String text) {
        event("value\t" + type + "\t" + fingerprint(text));
    }

    public static void doubleBits(Object input) {
        if (!(input instanceof Double d)) throw new IllegalStateException("unexpected merge operand");
        value("double_bits", Long.toHexString(Double.doubleToLongBits(d)));
    }

    public static void object(Object o) {
        if (o instanceof String s) value("text", s);
        else if (o instanceof String[] cells) value("row", Arrays.toString(cells));
        else if (o instanceof List<?> list) value("list", Arrays.deepToString(list.toArray()));
        else if (o instanceof Set<?> set) value("set", set.toString());
        else if (o instanceof Map<?, ?> map) value("map", map.toString());
        else if (o instanceof MeasDataRequest request) value("request", request.getDataSourceId());
        else if (o == null) value("null", "");
        else throw new IllegalStateException("unrecognized fixture value");
    }

    private static final class Adapter implements DevMeasureHis {
        final Map<String,String> sources = new HashMap<>();
        JSONObject read(String method, MeasDataRequest request) {
            String key = request.getDataSourceId();
            String result = sources.get(key);
            if (result == null) throw new MissingInput();
            event("read\t" + method + "\t" + key + "\t" + fingerprint(key) + "\t" + fingerprint(result));
            JSONObject answer = new JSONObject();
            answer.put("rows", result);
            return answer;
        }
        public JSONObject PwrgridMeasure(MeasDataRequest r) { return read("PwrgridMeasure", r); }
        public JSONObject AclineDevMeasure(MeasDataRequest r) { return read("AclineDevMeasure", r); }
        public JSONObject GeneratorDevMeasure(MeasDataRequest r) { return read("GeneratorDevMeasure", r); }
        public JSONObject DclineDevMeasure(MeasDataRequest r) { return read("DclineDevMeasure", r); }
    }

    static final class MissingInput extends RuntimeException {}

    private static String decode(String text) {
        return new String(Base64.getDecoder().decode(text), StandardCharsets.UTF_8);
    }

    public static void main(String[] args) throws IOException {
        var in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        salt = Base64.getDecoder().decode(in.readLine());
        if (salt.length != 32) throw new IllegalArgumentException();
        Adapter source = new Adapter();
        var params = in.readLine().split("\\t", -1);
        String line;
        while ((line = in.readLine()) != null) {
            var pair = line.split("\\t", -1);
            if (source.sources.put(pair[0], decode(pair[1])) != null) throw new IllegalArgumentException();
        }
        Analysis service = new Analysis(new Repository(new BusReader(source)));
        try {
            Object result = switch (params[0]) {
                case "stations" -> service.stations();
                case "circuits" -> service.circuits(Integer.parseInt(params[1]));
                case "demand" -> service.demand();
                case "status" -> service.status();
                case "heavy" -> service.heavy();
                case "flow" -> service.flow();
                case "channels" -> service.channels(Integer.parseInt(params[1]), decode(params[2]), decode(params[3]));
                case "margin" -> service.margin();
                case "balance" -> service.balance();
                case "risk" -> service.risk();
                default -> throw new IllegalArgumentException();
            };
            // The independent interpreter compares grouped doubles by their exact bits.
            if (params[0].equals("demand")) {
                StringJoiner values = new StringJoiner(",");
                ((Map<?, ?>) result).forEach((k, v) -> values.add(k + "="
                        + Long.toHexString(Double.doubleToLongBits((Double) v))));
                event("done\t" + fingerprint(values.toString()));
            } else {
                event("done\t" + fingerprint(String.valueOf(result)));
            }
        } catch (NumberFormatException e) { event("error\tnumber"); }
        catch (ArrayIndexOutOfBoundsException e) { event("error\tindex"); }
        catch (MissingInput e) { event("error\tmissing"); }
        catch (NullPointerException e) { event("error\tnull"); }
        catch (IllegalStateException e) {
            if (remaining <= 0) throw e;
            if (!"missing rating".equals(e.getMessage())) throw e;
            event("error\tguard");
        }
    }
}
