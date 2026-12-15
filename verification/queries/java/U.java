package sandbox.q;

public final class U {
    private final W w;
    public U(Port p) { w = new W(p); }

    public int a(int m, String s) {
        String v = w.x(s, m);
        if (v == null) return 0;
        String[] c = v.split(",", -1);
        return Integer.parseInt(c[0].isEmpty() ? c[1] : c[0]);
    }
    public int b(int m, int n, String s) {
        return Integer.parseInt(w.y(n, s, m));
    }
    public int c(String s, int n, int m) {
        return b(m, n, s) - a(m, s);
    }
    public void emit(String s, int n, int m) {
        System.out.println(a(m, s));
        System.out.println(b(m, n, s));
        System.out.println(c(s, n, m));
    }
}
