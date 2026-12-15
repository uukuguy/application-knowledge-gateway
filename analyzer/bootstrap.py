"""Read only class-file linkage data. Never resolve classes or invoke bootstraps.

JVMS §4.4 and §4.7.23. An invokedynamic instruction creates a function object.
It does not, by itself, call the referenced implementation.
"""

import re

STRING = "Ljava/lang/String;"
ROW = "[" + STRING
OBJECT = "Ljava/lang/Object;"
DOUBLE = "Ljava/lang/Double;"
LOOKUP = "Ljava/lang/invoke/MethodHandles$Lookup;"
METHOD_TYPE = "Ljava/lang/invoke/MethodType;"
METAFACTORY = (
    "java/lang/invoke/LambdaMetafactory.metafactory:("
    + LOOKUP
    + STRING
    + METHOD_TYPE * 2
    + "Ljava/lang/invoke/MethodHandle;"
    + METHOD_TYPE
    + ")Ljava/lang/invoke/CallSite;"
)
PREDICATE = "Ljava/util/function/Predicate;"
FUNCTION = "Ljava/util/function/Function;"
BIFUNCTION = "Ljava/util/function/BiFunction;"
REDUCERS = {"java/lang/Double." + k + ":(DD)D": k for k in ("sum", "min", "max")}
DYNAMIC = re.compile(
    r"\s*#([0-9]+),\s*0\s*// InvokeDynamic #([0-9]+):([^: ]+):(\S+)\s*"
)
# tag -> byte width, excluding the tag (Utf8 has a leading length)
WIDTH = {
    3: 4,
    4: 4,
    5: 8,
    6: 8,
    7: 2,
    8: 2,
    9: 4,
    10: 4,
    11: 4,
    12: 4,
    15: 3,
    16: 2,
    17: 4,
    18: 4,
    19: 2,
    20: 2,
}
UNSUPPORTED = {"bootstrap", "adapter", "target", "descriptor"}


def require(ok):
    if not ok:
        raise ValueError("inconsistent class file linkage")


class Buffer:
    def __init__(self, raw):
        self.raw = memoryview(raw)
        self.pos = 0

    def take(self, n):
        start = self.pos
        self.pos += n
        require(self.pos <= len(self.raw))
        return self.raw[start : self.pos]

    def number(self, n=2):
        return int.from_bytes(self.take(n), "big")

    def done(self):
        require(len(self.raw) == self.pos)


class ClassFile:
    def __init__(self, data):
        reader = Buffer(data)
        require(reader.number(4) == 0xCAFEBABE)
        reader.take(4)
        size = reader.number()
        self.pool = [None] * size
        i = 1
        while i < size:
            tag = reader.number(1)
            require(tag == 1 or tag in WIDTH)
            value = reader.take(reader.number() if tag == 1 else WIDTH[tag])
            self.pool[i] = (tag, value)
            i += 2 if tag in (5, 6) else 1
        require(i == size)
        flags = reader.number()
        self.owner = self.class_name(reader.number())
        reader.take(2)
        interfaces = [self.class_name(reader.number()) for _ in range(reader.number())]
        # Superinterfaces of an interface are not concrete implementations.
        self.implements = [] if flags & 0x0200 else interfaces
        self.codes = {}
        for is_method in (False, True):
            for _ in range(reader.number()):
                reader.take(2)
                name, desc = reader.number(), reader.number()
                for kind, body in self.attributes(reader):
                    if is_method and kind == b"Code":
                        mid = self.owner + "." + self.text(name) + ":" + self.text(desc)
                        require(mid not in self.codes)
                        body.take(4)
                        self.codes[mid] = body.take(body.number(4))
        self.bootstraps = []
        seen = False
        for kind, body in self.attributes(reader):
            if kind != b"BootstrapMethods":
                continue
            require(not seen)
            seen = True
            for _ in range(body.number()):
                handle = body.number()
                args = [body.number() for _ in range(body.number())]
                self.bootstraps.append((handle, args))
            body.done()
        reader.done()

    def attributes(self, reader):
        for _ in range(reader.number()):
            name = self.item(reader.number(), 1)
            yield name, Buffer(reader.take(reader.number(4)))

    def item(self, index, tag):
        require(
            0 < index < len(self.pool)
            and self.pool[index]
            and self.pool[index][0] == tag
        )
        return self.pool[index][1]

    def text(self, index):
        # Decode referenced method/owner names only, never copy the constant pool.
        return bytes(self.item(index, 1)).decode("utf-8")

    def class_name(self, index):
        return self.text(Buffer(self.item(index, 7)).number())

    def member(self, index):
        row = Buffer(self.item(index, 12))
        return self.text(row.number()), self.text(row.number())

    def static_handle(self, index):
        if self.pool_tag(index) != 15:
            return
        handle = Buffer(self.item(index, 15))
        if handle.number(1) != 6:  # REF_invokeStatic
            return
        ref = handle.number()
        if self.pool_tag(ref) != 10:  # only ordinary class methods
            return
        method = Buffer(self.item(ref, 10))
        owner = self.class_name(method.number())
        name, desc = self.member(method.number())
        return owner + "." + name + ":" + desc

    def pool_tag(self, index):
        require(0 < index < len(self.pool) and self.pool[index])
        return self.pool[index][0]

    def constant(self, method, offset):
        """Return a private view of a string at an actual ldc site for local matching."""
        code = self.codes[method]
        require(0 <= offset < len(code) and code[offset] in (0x12, 0x13))
        width = 1 if code[offset] == 0x12 else 2
        index = Buffer(code[offset + 1 :]).number(width)
        if self.pool_tag(index) == 8:
            return bytes(self.item(Buffer(self.item(index, 8)).number(), 1))

    def binding(self, caller, offset, arg):
        match = DYNAMIC.fullmatch(arg)
        require(match and caller in self.codes)
        index, ordinal = int(match[1]), int(match[2])
        code = self.codes[caller]
        require(
            bytes(code[offset : offset + 5])
            == b"\xba" + index.to_bytes(2, "big") + b"\0\0"
        )
        row = Buffer(self.item(index, 18))
        require(row.number() == ordinal and ordinal < len(self.bootstraps))
        name, desc = self.member(row.number())
        require((name, desc) == (match[3], match[4]))
        ref, args = self.bootstraps[ordinal]
        base = dict(caller=caller, offset=offset, pool=index, bootstrap=ordinal)
        if self.static_handle(ref) != METAFACTORY:
            return dict(base, gap="bootstrap")
        if len(args) != 3 or [self.pool_tag(i) for i in args] != [16, 15, 16]:
            return dict(base, gap="adapter")
        target = self.static_handle(args[1])
        if not target:
            return dict(base, gap="target")

        def method_type(i):
            return self.text(Buffer(self.item(i, 16)).number())

        record = dict(
            base,
            name=name,
            factory=desc,
            erased=method_type(args[0]),
            target=target,
            actual=method_type(args[2]),
        )
        if not role(record):
            return dict(base, gap="descriptor")
        return record


def role(record):
    """Accept an exact SAM and static implementation descriptor, never a name hint."""
    if "gap" in record:
        return
    sam = record["name"], record["erased"], record["actual"]
    target = record["target"]
    factory = record["factory"]
    if factory == "()" + BIFUNCTION:
        if sam == (
            "apply",
            "(" + OBJECT * 2 + ")" + OBJECT,
            "(" + DOUBLE * 2 + ")" + DOUBLE,
        ):
            return REDUCERS.get(target)
        return
    if target.partition(".")[0] != record["caller"].partition(".")[0]:
        return
    desc = target.partition(":")[2]
    if factory == "()" + FUNCTION:
        if (
            sam == ("apply", "(" + OBJECT + ")" + OBJECT, "(" + ROW + ")" + STRING)
            and desc == sam[2]
        ):
            return "map"
    elif re.fullmatch(r"\(I{0,4}\)" + PREDICATE, factory):
        if (
            sam == ("test", "(" + OBJECT + ")Z", "(" + ROW + ")Z")
            and desc == factory.partition(")")[0] + ROW + ")Z"
        ):
            return "filter"
