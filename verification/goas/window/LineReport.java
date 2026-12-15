package goas;

public final class LineReport {
    private final LineAnalysis analysis;
    public LineReport(LineAnalysis analysis) { this.analysis = analysis; }
    public int window(String id, String metric, String source, long start, long end,
                      int type, int interval, int step) {
        return analysis.returned(id, metric, source, start, end, type, interval, step);
    }
}
