package pulse;
public final class Policy {
    public static String evaluate(int change, int spread) {
        if (spread >= 500) return "WIDE";
        if (Math.abs(change) > 100) return "SHIFT";
        return "QUIET";
    }
}
