package goas.advanced;

import goas.Analysis;
import goas.Repository;
import java.util.*;
import java.util.concurrent.CompletableFuture;

/** Synthetic extension. Deliberately mixes explicit and late-bound calls. */
public final class Operations {
    interface Selection { boolean accept(int mw); }
    static final class Positive implements Selection {
        public boolean accept(int mw) { return mw >= 90; }
    }
    static final class Absolute implements Selection {
        public boolean accept(int mw) { return Math.abs(mw) >= 90; }
    }

    private final Repository repo;
    private final Analysis analysis;
    private final Selection policy;
    private Integer cachedLimit;

    public Operations(Repository repo, boolean absolute) {
        this.repo = repo;
        this.analysis = new Analysis(repo);
        this.policy = absolute ? new Absolute() : new Positive();
    }

    public Set<String> selectedLines() {
        Set<String> ids = new TreeSet<>();
        for (String[] row : repo.lines())
            if (policy.accept(Integer.parseInt(row[2]))) ids.add(row[0]);
        return ids;
    }

    public int effectiveLimit() {
        if (cachedLimit == null) {
            String[] choices = repo.limit().split(",", -1);
            try {
                cachedLimit = Integer.valueOf(choices[0]);
            } catch (NumberFormatException invalidPrimary) {
                cachedLimit = Integer.valueOf(choices[1]);
            }
        }
        return cachedLimit;
    }

    public int asyncBalance() {
        return CompletableFuture.supplyAsync(analysis::balance).join();
    }

    private int sum(List<String[]> rows, int start, int end) {
        if (start == end) return 0;
        if (end - start == 1) return Integer.parseInt(rows.get(start)[1]);
        int mid = (start + end) / 2;
        return sum(rows, start, mid) + sum(rows, mid, end);
    }

    public int totalLoadKw() {
        List<String[]> rows = repo.loads();
        return sum(rows, 0, rows.size());
    }

    public int reflectedFlow() throws ReflectiveOperationException {
        return (Integer) Analysis.class.getMethod("flow").invoke(analysis);
    }

    public void print() throws ReflectiveOperationException {
        System.out.println(selectedLines());
        System.out.println(effectiveLimit());
        System.out.println(effectiveLimit());
        System.out.println(asyncBalance());
        System.out.println(totalLoadKw());
        System.out.println(reflectedFlow());
    }
}
