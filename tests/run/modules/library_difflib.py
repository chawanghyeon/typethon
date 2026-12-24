import difflib
from difflib import Differ, SequenceMatcher, get_close_matches

OLD = "one\ntwo\nthree\nfour\nfive\nsix\nseven\neight\nnine\nten\neleven\ntwelve\n"
NEW = "zero\none\ntree\nfour\nfive\nsix\nseven\neight\nnine\nten\neleven!\ntwelve\nend\n"
POEM = (
    "Beautiful is better than ugly.\nExplicit is better than implicit.\nSimple is better than complex.\n\tTabs\there\n"
)
SONG = "Beautiful is better than ugly.\nSimple is better than complex.\nComplicated is better.\n\tTabs \tthere\n"


def is_space(ch: str) -> bool:
    return ch == " "


def is_comment(line: str) -> bool:
    return line.startswith("#")


def refused(n: int, cutoff: float) -> str:
    try:
        return str(get_close_matches("a", ["a", "b"], n, cutoff))
    except ValueError as e:
        return f"ValueError: {e}"


def matches() -> None:
    s = SequenceMatcher(None, "abxcd", "abcd")
    print(s.get_matching_blocks())
    for a, b, size in s.get_matching_blocks():
        print(a, b, size)
    print(s.get_opcodes())
    print(s.ratio(), s.quick_ratio(), s.real_quick_ratio())
    found = s.find_longest_match(0, 5, 0, 4)
    print(found, found.a, found.b, found.size, s.find_longest_match(3), s.find_longest_match(0, 0, 0, 0))
    s.set_seqs("qabxcd", "abycdf")
    for tag, i1, i2, j1, j2 in s.get_opcodes():
        print(f"{tag:7} a[{i1}:{i2}] --> b[{j1}:{j2}]")
    s.set_seq1("abycdf")
    print(s.ratio(), s.get_opcodes())
    s.set_seq2("")
    print(s.ratio(), s.get_matching_blocks())
    print(SequenceMatcher(None, "", "").ratio(), SequenceMatcher(a="tide", b="diet").ratio())
    print(SequenceMatcher(None, "diet", "tide", autojunk=False).ratio())


def junk() -> None:
    plain = SequenceMatcher(None, " abcd", "abcd abcd")
    print(plain.find_longest_match(0, 5, 0, 9))
    spaced = SequenceMatcher(is_space, " abcd", "abcd abcd")
    print(spaced.find_longest_match(0, 5, 0, 9), sorted(spaced.bjunk), spaced.b2j)  # type: ignore
    first = "private Thread currentThread;"
    s = SequenceMatcher(lambda x: x == " ", first, "private volatile Thread currentThread;")
    print(round(s.ratio(), 3), s.get_opcodes())
    popular = SequenceMatcher(None, "ab" * 60 + "c", "ab" * 120 + "c")
    print(sorted(popular.bpopular), popular.ratio(), popular.get_matching_blocks())  # type: ignore
    kept = SequenceMatcher(None, "ab" * 60 + "c", "ab" * 120 + "c", autojunk=False)
    print(len(kept.bpopular), round(kept.ratio(), 6), kept.get_matching_blocks())  # type: ignore


def lists() -> None:
    a, b = OLD.splitlines(), NEW.splitlines()
    s = SequenceMatcher(None, a, b)
    print(round(s.ratio(), 6), s.get_matching_blocks())
    for group in s.get_grouped_opcodes(2):
        print(group)
    numbers = SequenceMatcher(None, [1, 2, 3, 5, 8], [1, 3, 5, 7, 8])
    print(numbers.get_opcodes(), numbers.ratio(), numbers.quick_ratio())
    same = SequenceMatcher(None, [1, 2], [1, 2])
    print([group for group in same.get_grouped_opcodes()])


def close() -> None:
    print(get_close_matches("appel", ["ape", "apple", "peach", "puppy"]))
    words = ["while", "wheel", "white", "except", "where", "whale"]
    print(get_close_matches("wheel", words), get_close_matches("whil", words, 1), get_close_matches("Apple", words))
    print(difflib.get_close_matches("accept", words, n=2, cutoff=0.1))
    print(refused(0, 0.5), refused(1, 1.5), refused(-3, 0.1), refused(2, 1.0))


def files() -> None:
    a, b = OLD.splitlines(True), NEW.splitlines(True)
    print("".join(difflib.unified_diff(a, b, "old.txt", "new.txt")), end="")
    print("".join(difflib.unified_diff(a, b, "old", "new", "2024-01-02", "2024-03-04", n=0)), end="")
    print("".join(difflib.context_diff(a, b, "old.txt", "new.txt", n=1)), end="")
    before, after = ["a", "b"], ["a", "c"]
    bare = difflib.unified_diff(before, after, fromfile="x", tofile="y", lineterm="")
    print("\n".join(bare))
    print(list(difflib.unified_diff(a, a)), list(difflib.context_diff([], ["new\n"], tofiledate="now")))
    print(list(difflib.unified_diff(["gone"], [])))


def deltas() -> None:
    a, b = POEM.splitlines(True), SONG.splitlines(True)
    delta = list(difflib.ndiff(a, b))
    for line in delta:
        print(repr(line))
    print("".join(difflib.restore(delta, 1)) == POEM, "".join(difflib.restore(delta, 2)) == SONG)
    try:
        print(list(difflib.restore(delta, 3)))
    except ValueError as e:
        print(e)
    print("".join(Differ().compare(["one\n", "two\n", "three\n"], ["ore\n", "tree\n", "emu\n"])), end="")
    differ = Differ(linejunk=is_comment, charjunk=difflib.IS_CHARACTER_JUNK)
    print(list(differ.compare(["# x\n", "a = 1\n"], ["# x\n", "a  = 2\n", "# y\n"])))
    print(list(difflib.ndiff(["a b\n"], ["a  b\n"], charjunk=None)), list(difflib.ndiff(["a b\n"], ["a  b\n"])))
    print(list(difflib.ndiff(["\n", "x\n"], ["#\n", "x\n"], difflib.IS_LINE_JUNK)))
    print([difflib.IS_LINE_JUNK(line) for line in ("\n", "  #   \n", "hello\n", "##", "")])
    print([difflib.IS_CHARACTER_JUNK(ch) for ch in (" ", "\t", "\n", "x")])


def main() -> None:
    matches()
    junk()
    lists()
    close()
    files()
    deltas()


if __name__ == "__main__":
    main()
