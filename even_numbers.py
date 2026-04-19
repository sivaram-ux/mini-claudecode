#!/usr/bin/env python3
"""Print all even numbers up to a given integer n (inclusive).

The script reads an integer from standard input and outputs the even numbers
separated by spaces on a single line. If the input is not a positive integer,
the script prints nothing.
"""

def even_numbers_up_to(n: int) -> list[int]:
    """Return a list of even numbers from 0 up to and including *n*.

    Args:
        n: The upper bound (inclusive). Must be non‑negative.
    Returns:
        List of even integers.
    """
    if n < 0:
        return []
    # Starting from 0 if n >= 0, step by 2.
    return list(range(0, n + 1, 2))


def main() -> None:
    try:
        user_input = input("Enter a positive integer n: ")
        n = int(user_input)
    except (ValueError, TypeError):
        # Invalid input – nothing to output.
        return
    evens = even_numbers_up_to(n)
    if evens:
        print(" ".join(map(str, evens)))


if __name__ == "__main__":
    main()
