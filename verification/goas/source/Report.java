package goas;

public final class Report {
    private final Analysis service;
    public Report(Analysis service) { this.service = service; }

    public void print(int voltage, int day, String from, String to) {
        System.out.println(service.stations());
        System.out.println(service.circuits(voltage));
        System.out.println(service.demand());
        System.out.println(service.status());
        System.out.println(service.heavy());
        System.out.println(service.flow());
        System.out.println(service.channels(day, from, to));
        System.out.println(service.margin());
        System.out.println(service.balance());
        System.out.println(service.risk());
    }
}
