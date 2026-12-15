package dispatch;

// Synthetic only. A generic reader can delegate to a second reader of the
// same type before consulting another injected interface.
interface Reader<T> {
    int read(T id);
}

final class Parsed implements Reader<String> {
    private final Feed feed;
    private final Reader<String> next;

    Parsed(Feed feed, Reader<String> next) {
        this.feed = feed;
        this.next = next;
    }

    public int read(String id) {
        if (next != null) return next.read(id);
        return feed.read(Integer.parseInt(id));
    }

    // Neither an implementation of Reader.read nor a collectible entry.
    public int read(byte id) { return -1; }
}

final class Fixed implements Reader<String> {
    public int read(String id) { return 7; }
}

public final class Layered {
    private final Reader<String> source;
    public Layered(Reader<String> source) { this.source = source; }
    public int result(String id) { return source.read(id) * 2; }
}

final class LayeredRun implements Bus {
    private String source = "none";
    public int get(int id) { source = "I"; return id + 4; }
    public int get(long id) { source = "J"; return (int) id + 4; }
    public int get(byte id) { throw new AssertionError(); }

    private void show(Reader<String> reader) {
        source = "none";
        int value = new Layered(reader).result("3");
        System.out.println(value + "\t" + source);
    }

    public static void main(String[] args) {
        LayeredRun port = new LayeredRun();
        port.show(new Parsed(new First(port), null));
        port.show(new Parsed(new First(port), new Parsed(new Second(port), null)));
        port.show(new Parsed(new First(port), new Fixed()));
        port.show(new Parsed(new Local(), null));
        port.show(new Fixed());
    }
}
