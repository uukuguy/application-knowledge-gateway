package dispatch;

// Synthetic injected reader. Equal results can come from different sources.
interface Bus {
    int get(int id);
    int get(long id);
    int get(byte id);
}

interface Feed {
    int read(int id);
}

interface Marker<T> {}
final class First implements Feed, java.io.Serializable {
    private final Bus bus;
    First(Bus bus) { this.bus = bus; }
    public int read(int id) { return value(id); }
    private int value(int id) { return bus.get(id); }
    public int read(byte id) { return bus.get(id); }
}

final class Second implements Marker<String>, Feed {
    private final Bus bus;
    Second(Bus bus) { this.bus = bus; }
    public int read(int id) { return bus.get((long) id); }
}

final class Local implements Feed {
    public int read(int id) { return 7; }
}

final class Unrelated {
    private final Bus bus;
    Unrelated(Bus bus) { this.bus = bus; }
    public int read(int id) { return bus.get((byte) id); }
}

public final class Deferred {
    private final Feed feed;
    public Deferred(Feed feed) { this.feed = feed; }
    public int result(int id) { return 2 * obtain(id); }
    private int obtain(int id) { return feed.read(id); }
}

final class Run implements Bus {
    private String source = "none";
    public int get(int id) { source = "I"; return 7; }
    public int get(long id) { source = "J"; return 7; }
    public int get(byte id) { throw new AssertionError(); }

    public static void main(String[] args) {
        Run port = new Run();
        for (Feed feed : new Feed[] {new First(port), new Second(port), new Local()}) {
            port.source = "none";
            int result = new Deferred(feed).result(3);
            System.out.println(feed.getClass().getName() + "\t" + result + "\t" + port.source);
        }
    }
}
