package fixture.probe;

import java.lang.classfile.*;
import java.lang.classfile.attribute.CodeAttribute;
import java.lang.classfile.instruction.*;
import java.lang.constant.*;
import java.lang.reflect.AccessFlag;
import java.nio.file.*;
import java.util.*;

import static java.lang.constant.ConstantDescs.*;

/** JDK 25 build step, limited to the fixed, freshly compiled GOAS fixture. */
public final class Observe {
    private static final String MERGE = "java/util/Map.merge:(Ljava/lang/Object;Ljava/lang/Object;Ljava/util/function/BiFunction;)Ljava/lang/Object;";
    private static final ClassDesc TRACE = ClassDesc.of("fixture.probe.Recorder");
    private static final MethodTypeDesc EVENT = MethodTypeDesc.of(CD_void, CD_String);
    private static final MethodTypeDesc OBJECT = MethodTypeDesc.of(CD_void, CD_Object);
    private static final MethodTypeDesc INTEGER = MethodTypeDesc.of(CD_void, CD_int);

    private static void event(CodeBuilder code, String marker) {
        code.ldc(marker).invokestatic(TRACE, "event", EVENT);
    }

    private static void begin(CodeBuilder code, MethodModel method, String name) {
        event(code, "enter\t" + name);
        int slot = method.flags().has(AccessFlag.STATIC) ? 0 : 1;
        for (ClassDesc type : method.methodTypeSymbol().parameterList()) {
            switch (type.descriptorString().charAt(0)) {
                case 'I', 'Z' -> code.iload(slot).invokestatic(TRACE, "number", INTEGER);
                case 'L', '[' -> code.aload(slot).invokestatic(TRACE, "object", OBJECT);
                default -> throw new IllegalArgumentException("unexpected fixture argument");
            }
            slot++;
        }
    }

    private static CodeTransform trace(String owner, MethodModel method, CodeAttribute body) {
        String name = owner + "." + method.methodName().stringValue() + ":" + method.methodType().stringValue();
        Set<Integer> destinations = new HashSet<>();
        int pos = 0;
        for (CodeElement element : body) {
            if (!(element instanceof Instruction ins)) continue;
            if (ins.sizeInBytes() <= 0 || ins instanceof TableSwitchInstruction
                    || ins instanceof LookupSwitchInstruction) {
                throw new IllegalArgumentException("unexpected fixture instruction");
            }
            pos += ins.sizeInBytes();
            if (ins instanceof BranchInstruction jump) {
                destinations.add(pos);
                destinations.add(body.labelToBci(jump.target()));
            }
        }
        if (pos != body.codeLength() || !body.exceptionHandlers().isEmpty()) {
            throw new IllegalArgumentException("uncovered fixture code");
        }
        return CodeTransform.ofStateful(() -> new CodeTransform() {
            int pc = 0;
            public void accept(CodeBuilder b, CodeElement e) {
                if (e instanceof Instruction ins) {
                    int original = pc;
                    boolean merging = false;
                    if (pc == 0) begin(b, method, name);
                    if (destinations.contains(pc)) event(b, "land\t" + pc);
                    int next = pc + ins.sizeInBytes();
                    if (ins instanceof BranchInstruction jump) {
                        int target = body.labelToBci(jump.target());
                        event(b, "jump\t" + pc + "\t" + ins.opcode() + "\t" + target + "\t" + next);
                    } else if (ins instanceof InvokeInstruction call) {
                        String type = call.owner().asInternalName();
                        String callee = type + "." + call.name().stringValue() + ":" + call.type().stringValue();
                        if (!call.name().equalsString("<init>")) event(b, "call\t" + pc + "\t" + callee);
                        if (MERGE.equals(callee)) {
                            // Stack is Map, key, value, reducer. Keep the real call and
                            // its return value, observing the two inputs before it runs.
                            int reducer = b.allocateLocal(TypeKind.REFERENCE);
                            int value = b.allocateLocal(TypeKind.REFERENCE);
                            event(b, "merge\t" + pc);
                            b.astore(reducer).astore(value).dup().invokestatic(TRACE, "object", OBJECT);
                            b.aload(value).dup().invokestatic(TRACE, "doubleBits", OBJECT).aload(reducer);
                            merging = true;
                        }
                    } else if (ins instanceof InvokeDynamicInstruction) {
                        event(b, "dynamic\t" + pc);
                    } else if (ins instanceof ReturnInstruction) {
                        event(b, "exit\t" + pc);
                        switch (ins.opcode()) {
                            case ARETURN -> b.dup().invokestatic(TRACE, "object", OBJECT);
                            case IRETURN -> b.dup().invokestatic(TRACE, "number", INTEGER);
                            case RETURN -> event(b, "void");
                            default -> throw new IllegalArgumentException("unexpected fixture return");
                        }
                    }
                    pc = next;
                    b.with(e);
                    if (merging) {
                        event(b, "merged\t" + original);
                        b.dup().invokestatic(TRACE, "doubleBits", OBJECT);
                    } else if (ins.opcode() == Opcode.IADD || ins.opcode() == Opcode.ISUB) {
                        event(b, "step\t" + original + "\t" + ins.opcode());
                        b.dup().invokestatic(TRACE, "number", INTEGER);
                    }
                } else {
                    b.with(e);
                }
            }
        });
    }

    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]);
        ClassFile api = ClassFile.of();
        for (String type : List.of("BusReader", "Repository", "Rules", "Analysis")) {
            String owner = "goas/" + type;
            ClassModel model = api.parse(root.resolve(owner + ".class"));
            if (!model.thisClass().asInternalName().equals(owner)) throw new IllegalArgumentException();
            byte[] result = api.transformClass(model, (builder, element) -> {
                if (element instanceof MethodModel m && !m.methodName().stringValue().startsWith("<")) {
                    var body = (CodeAttribute) m.code().orElseThrow();
                    builder.transformMethod(m, MethodTransform.transformingCode(trace(owner, m, body)));
                } else {
                    builder.with(element);
                }
            });
            Path output = Path.of(args[1]).resolve(owner + ".class");
            Files.createDirectories(output.getParent());
            Files.write(output, result, StandardOpenOption.CREATE_NEW);
        }
    }
}
