package pulse;
public final class Analysis {
    private final Reader source;
    public Analysis(Reader source) { this.source = source; }
    public int change() {
        String[] frame = source.sample().split(",", -1);
        return Integer.parseInt(frame[1]) - Integer.parseInt(frame[0]);
    }
    public int spread() {
        String[] frame = source.sample().split(",", -1);
        return Integer.parseInt(frame[3]) - Integer.parseInt(frame[2]);
    }
    public String classify() {
        return Policy.evaluate(change(), spread());
    }
}
