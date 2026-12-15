package dispatch;

import java.lang.StackWalker.StackFrame;
import java.util.List;
import java.util.StringJoiner;

/** Samples only the fixed training program at its two synthetic bus overloads. */
public final class Witness implements Bus {
    private String observation = "";

    private void capture() {
        if (!observation.isEmpty()) throw new AssertionError("multiple reads");
        List<StackFrame> frames = StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE)
                .walk(s -> s.toList());
        StackFrame current = frames.get(1);
        if (!current.getClassName().equals(Witness.class.getName())) throw new AssertionError();
        StringJoiner sample = new StringJoiner("\t");
        sample.add(Bus.class.getName().replace('.', '/') + "." + current.getMethodName()
                + ":" + current.getDescriptor());
        for (int i = 2; i < frames.size(); i++) {
            StackFrame f = frames.get(i);
            if (f.getClassName().equals(Witness.class.getName())) break;
            sample.add(f.getClassName().replace('.', '/') + "." + f.getMethodName()
                    + ":" + f.getDescriptor());
            sample.add(Integer.toString(f.getByteCodeIndex()));
        }
        observation = sample.toString();
    }

    public int get(int id) { capture(); return id + 4; }
    public int get(long id) { capture(); return (int) id + 4; }
    public int get(byte id) { throw new AssertionError("unrelated overload"); }

    private void show(int value) {
        System.out.println(value + "\t" + observation);
        observation = "";
    }

    public static void main(String[] args) {
        Witness p = new Witness();
        First first = new First(p);
        Second second = new Second(p);
        Local local = new Local();
        for (Feed feed : new Feed[] {first, second, local}) {
            p.show(new Deferred(feed).result(3));
        }
        p.show(new Layered(new Parsed(first, null)).result("3"));
        p.show(new Layered(new Parsed(first, new Parsed(second, null))).result("3"));
        p.show(new Layered(new Parsed(first, new Fixed())).result("3"));
        p.show(new Layered(new Parsed(local, null)).result("3"));
        p.show(new Layered(new Fixed()).result("3"));
    }
}
