import os
import tempfile


def main() -> None:
    with tempfile.TemporaryDirectory() as given:
        top = os.path.realpath(given)
        os.makedirs(top + "/a/b")
        open(top + "/a/f", "w").close()
        for aim, name in [("a", "l1"), ("l1/b", "l2"), ("../l2", "a/b/up"), ("loop2", "loop1"), ("loop1", "loop2"), ("none/x", "gone"), (top + "/a/b", "abs"), ("self", "self"), ("a/f", "file")]:
            os.symlink(aim, os.path.join(top, name))
        for path in ["l1", "l2/up/../..", "abs/./x//y", "loop1/z", "gone/../a", "self", "self/../a", "nope/../l2", "a/b/up/up/up", "l1/l1"]:
            for strict in (False, True):
                try:
                    print(path, strict, os.path.realpath(top + "/" + path, strict=strict).replace(top, "T"))
                except OSError as e:
                    print(path, strict, str(e).replace(top, "T"))
        os.chdir(top)
        print(os.path.realpath("l2").replace(top, "T"), os.path.realpath("/"), os.path.realpath("").replace(top, "T"), os.path.realpath("/.."))
        os.chdir("/")


if __name__ == "__main__":
    main()
