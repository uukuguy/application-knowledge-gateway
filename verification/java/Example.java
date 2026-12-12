package fixture;

// A deliberately synthetic chain. The source returns no production data.
interface Bus {
    String query(String key);
    String query(int otherOperation);
}

final class Access {
    private final Bus bus;
    Access(Bus bus) { this.bus = bus; }
    String rows() { return this.bus.query("fixture-only"); }
    String ignored() { return this.bus.query(100); }
}

public final class Example {
    static {
        if (System.nanoTime() != 0) throw new AssertionError("never load this application");
    }
    private String load(Access access) { return access.rows(); }
    public String list(Access access) { return load(access); }
    public String decoy() { return "fixture/Bus.query:(Ljava/lang/String;)Ljava/lang/String;"; }
}
