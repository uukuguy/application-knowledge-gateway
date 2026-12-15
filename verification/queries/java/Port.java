package sandbox.q;

// A synthetic bus boundary. No SDK, database or network dependency.
public interface Port {
    String r(String template, String text, int first, int second);
    String r(String template, int decoy);
}
