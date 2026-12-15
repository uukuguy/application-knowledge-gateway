package goas;
import java.util.*;
import java.util.stream.Collectors;

public final class Analysis {
    private final Repository repo;
    public Analysis(Repository repo) { this.repo = repo; }

    public String stations() {
        return repo.stations().stream().map(r -> r[0] + ":" + r[1]).collect(Collectors.joining(","));
    }
    public String circuits(int kv) {
        return repo.lines().stream().filter(r -> Integer.parseInt(r[1]) == kv)
                .map(r -> r[0]).collect(Collectors.joining(","));
    }
    public Map<String,Double> demand() {
        Map<String,Double> mw = new TreeMap<>();
        for (String[] row : repo.loads())
            mw.merge(row[0], Integer.parseInt(row[1]) / 1000.0, Double::sum);
        return mw;
    }
    public Map<String,String> status() {
        Map<String,String> result = new TreeMap<>();
        for (String[] r : repo.generators())
            result.put(r[0], !"ok".equals(r[2]) ? "UNKNOWN" :
                    Integer.parseInt(r[1]) > 0 ? "RUN" : "STOP");
        return result;
    }
    public Set<String> heavy() {
        Map<String,Integer> ratings = Rules.values(repo.ratings(), 1);
        Set<String> result = new TreeSet<>();
        for (String[] line : repo.lines()) {
            Integer rating = ratings.get(line[0]);
            if (rating == null || rating <= 0) throw new IllegalStateException("missing rating");
            if (Math.abs(Long.parseLong(line[2])) * 10 >= rating * 9L) result.add(line[0]);
        }
        return result;
    }
    public int flow() {
        Map<String,Integer> power = Rules.values(repo.lines(), 2);
        int total = 0;
        for (String[] member : repo.members())
            total += power.get(member[0]) * Integer.parseInt(member[1]);
        return total;
    }
    public Set<String> channels(int day, String from, String to) {
        Set<String> valid = Rules.active(repo.history(), day, from, to);
        Set<String> ids = new TreeSet<>();
        for (List<String[]> source : Arrays.asList(repo.lines(), repo.direct(), repo.members()))
            for (String[] row : source) if (valid.contains(row[0])) ids.add(row[0]);
        return ids;
    }
    public int margin() {
        String[] limits = repo.limit().split(",", -1);
        return Integer.parseInt(limits[0].isEmpty() ? limits[1] : limits[0]) - Math.abs(flow());
    }
    public int balance() {
        String[] energy = repo.energy().split(",", -1);
        String imported = energy[1].isEmpty() ? repo.backup() : energy[1];
        return Integer.parseInt(energy[0]) + Integer.parseInt(imported) - Integer.parseInt(energy[2]);
    }
    public String risk() {
        return Rules.classify(margin(), !heavy().isEmpty(), balance());
    }
}
