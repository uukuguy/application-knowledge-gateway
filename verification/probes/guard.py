"""Shared, fixed diagnostics for local comparisons. Never pass row values here."""


class Stopped(ValueError):
    """A probe condition failed without exposing a provider response."""


def check(ok, reason):
    if not ok:
        raise Stopped(reason)
