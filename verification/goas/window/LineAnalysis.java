package goas;

public final class LineAnalysis {
    private final LineRepository repository;
    public LineAnalysis(LineRepository repository) { this.repository = repository; }
    public int returned(String id, String metric, String source, long start, long end,
                        int type, int interval, int step) {
        return LineCount.returned(id, repository.records(id, metric, source, start, end, type, interval, step));
    }
}
