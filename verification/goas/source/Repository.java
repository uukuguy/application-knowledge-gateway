package goas;
import java.util.*;

public final class Repository {
    private final BusReader reader;
    public Repository(BusReader reader) { this.reader = reader; }

    private List<String[]> rows(String value) {
        List<String[]> result = new ArrayList<>();
        if (value != null && !value.isEmpty())
            for (String row : value.split(";")) result.add(row.split(",", -1));
        return result;
    }

    public List<String[]> stations() { return rows(reader.grid("stations")); }
    public List<String[]> loads() { return rows(reader.grid("loads")); }
    public List<String[]> generators() { return rows(reader.units()); }
    public List<String[]> lines() { return rows(reader.lines()); }
    public List<String[]> direct() { return rows(reader.dc()); }
    public List<String[]> members() { return rows(reader.grid("members")); }
    public List<String[]> ratings() { return rows(reader.grid("ratings")); }
    public List<String[]> history() { return rows(reader.grid("history")); }
    public String limit() { return reader.grid("limit"); }
    public String energy() { return reader.grid("energy"); }
    public String backup() { return reader.grid("backup"); }
}
