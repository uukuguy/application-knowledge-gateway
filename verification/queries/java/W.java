package sandbox.q;

final class W {
    private final Port p;
    W(Port p) { this.p = p; }
    String x(String s, int m) {
        return p.r("SELECT base_qty, alt_qty FROM stock_plan WHERE area_code = ? AND start_day <= ? AND end_day > ?", s, m, m);
    }
    String y(int n, String s, int m) {
        return p.r("SELECT stock_qty FROM stock_obs WHERE area_code = ? AND asof_day = ? AND batch_no = ?", s, m, n);
    }
    String z() {
        return p.r("SELECT hidden FROM not_allowed WHERE secret = ?", 42);
    }
}
