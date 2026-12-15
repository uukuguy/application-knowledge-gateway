package akg.bridge;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

/** Synthetic test only. No SDK, application, MCP host or network on this classpath. */
public final class ProgramReplay {
    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        Map<BusinessProgram.Input, String> values = new EnumMap<>(BusinessProgram.Input.class);
        for (BusinessProgram.Input input : BusinessProgram.Input.values())
            values.put(input, Objects.requireNonNull(in.readLine()));
        try {
            Object result = BusinessProgram.run(input -> {
                System.out.println(input.name());
                return values.get(input);
            });
            System.out.println("done " + result);
        } catch (RuntimeException error) {
            System.out.println("error " + error.getClass().getName());
        }
    }
}
