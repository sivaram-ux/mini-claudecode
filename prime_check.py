from __future__ import annotations

import sys
from typing import Iterable


def is_prime(n: int) -> bool:
    """Return ``True`` if *n* is a prime number, ``False`` otherwise.

    Args:
        n: Integer to test. Negative numbers, 0 and 1 are not prime.
    """
    if n <= 1:
        return False
    if n <= 3:
        return True
    if n % 2 == 0 or n % 3 == 0:
        return False
    i = 5
    # check up to sqrt(n) using 6k ± 1 optimisation
    while i * i <= n:
        if n % i == 0 or n % (i + 2) == 0:
            return False
        i += 6
    return True


def check_numbers(numbers: Iterable[int]) -> None:
    """Print whether each number in *numbers* is prime.

    Example output::

        7 is prime
        10 is not prime
    """
    for n in numbers:
        result = "prime" if is_prime(n) else "not prime"
        print(f"{n} is {result}")


if __name__ == "__main__":
    # Accept numbers as command‑line arguments; if none are given, read from stdin.
    if len(sys.argv) > 1:
        try:
            nums = [int(arg) for arg in sys.argv[1:]]
        except ValueError as exc:
            sys.exit(f"Error: all arguments must be integers – {exc}")
    else:
        # read space‑separated integers from stdin
        try:
            nums = [int(tok) for tok in sys.stdin.read().split()]
        except ValueError as exc:
            sys.exit(f"Error: input must contain only integers – {exc}")
    check_numbers(nums)
