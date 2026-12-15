package pulse;
public final class Panel {
    private final Analysis analysis;
    public Panel(Analysis analysis) { this.analysis = analysis; }
    public void display() {
        System.out.println(analysis.change());
        System.out.println(analysis.spread());
        System.out.println(analysis.classify());
    }
}
