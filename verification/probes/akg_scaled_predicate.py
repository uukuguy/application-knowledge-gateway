"""Pure integer comparison for isolated studies. No source access or tool dispatch."""

from operator import ge, gt, le, lt


def compare_magnitude(x: int, y: int, a: int, relation: str, b: int) -> bool:
    """Compare |x| * a with y * b on the common exact domain of Python and Java.

    x and y must already be paired by the caller, in the same unit. A missing,
    nonpositive or out-of-range reference cannot be treated as a false result.
    This calculation deliberately declines overflowing JVM products.
    """
    operations = {"ge": ge, "gt": gt, "le": le, "lt": lt}
    if (
        any(type(v) is not int for v in (x, y, a, b))
        or not -(2**63) <= x < 2**63
        or not 0 < y < 2**31
        or not (1 <= a <= 999999 and 1 <= b <= 999999)
        or type(relation) is not str
        or relation not in operations
    ):
        raise ValueError("invalid magnitude comparison")
    if abs(x) > (2**63 - 1) // a:
        raise OverflowError("outside the exact signed 64-bit comparison domain")
    return operations[relation](abs(x) * a, y * b)
