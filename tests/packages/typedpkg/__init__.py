from typedpkg.shapes import Circle, Tag, unit

LIMIT = 10
__all__ = ["LIMIT", "Circle", "Tag", "unit"]


def count(text, letter=None):
    return len(text) if letter is None else text.count(letter)


def words(text):
    return text.split()


def pick(xs, i=None):
    return list(xs) if i is None else xs[i]


def found(text, letter):
    return letter if letter in text else None


def table(text):
    return {word: len(word) for word in text.split()}


def loose(x):
    return x


def lying():
    return "seven"
