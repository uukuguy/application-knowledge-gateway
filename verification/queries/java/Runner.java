package sandbox.q;

// This independent reference implements only the fixed synthetic fixture cases.
public final class Runner implements Port {
    public String r(String template, int decoy) { throw new AssertionError(); }
    public String r(String template, String area, int a, int b) {
        if (template.equals("SELECT stock_qty FROM stock_obs WHERE area_code = ? AND asof_day = ? AND batch_no = ?"))
            return Integer.toString(10 * a + b + ("S".equals(area) ? 30 : 0));
        boolean inclusive = template.equals("SELECT base_qty, alt_qty FROM stock_plan WHERE area_code = ? AND start_day <= ? AND end_day > ?");
        boolean exclusive = template.equals("SELECT base_qty, alt_qty FROM stock_plan WHERE area_code = ? AND start_day < ? AND end_day > ?");
        if (!inclusive && !exclusive) throw new AssertionError();
        if ((inclusive ? 5 <= a : 5 < a) && 9 > b) {
            if ("N".equals(area)) return "100,55";
            if ("S".equals(area)) return ",72";
        }
        return null;
    }

    public static void main(String[] args) {
        U service = new U(new Runner());
        for (int i = 0; i < args.length; i += 3)
            service.emit(args[i], Integer.parseInt(args[i+1]), Integer.parseInt(args[i+2]));
    }
}
