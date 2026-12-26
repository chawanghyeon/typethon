from difflib import Match, SequenceMatcher


def longest(a: str, b: str) -> list[Match]:
    return SequenceMatcher(None, a, b).get_matching_blocks()
