"""Counter with intentional off-by-one bug."""


def increment(value: int) -> int:
    return value  # bug: should add 1
