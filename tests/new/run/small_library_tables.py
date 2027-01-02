import calendar
import difflib
import html
import ipaddress
import keyword
import shlex
import stat


def parts(x: int | str | tuple[int | str, int | str]) -> str:
    if isinstance(x, tuple):
        a, b = x
        return f"{a}/{b}"
    return str(x)


def main() -> None:
    print(keyword.iskeyword("while"), keyword.issoftkeyword("match"), len(keyword.kwlist))
    print(stat.filemode(0o100644), stat.filemode(0o41755), stat.S_ISDIR(0o40755), oct(stat.S_IMODE(0o100644)))
    print(calendar.monthrange(2024, 2)[1], calendar.isleap(1900), calendar.day_name[0], calendar.month_abbr[12])
    print(html.escape("<a href='x'>"), html.unescape("&lt;caf&eacute;&gt; &#8364;"))
    print(shlex.split("cp 'my file' \"to here\""), shlex.join(["a b", "c"]))
    lines = difflib.unified_diff(["a", "b"], ["a", "c"], "old", "new", lineterm="")
    print("\n".join(lines))
    print(difflib.SequenceMatcher(None, "abcd", "abxd").ratio())
    print(difflib.get_close_matches("appel", ["ape", "apple", "peach"]))
    net = ipaddress.ip_network("10.0.0.0/30")
    small = ipaddress.IPv4Network("10.0.0.0/30")
    print([str(host) for host in small.hosts()], ipaddress.ip_address("10.0.0.2") in net)
    halves = list(ipaddress.IPv4Network("10.0.0.0/24").subnets())
    print(list(ipaddress.collapse_addresses(halves)))
    print(ipaddress.IPv4Network(("10.1.0.0", 16)))
    pair = ("x", "y")
    print(parts(("a", 1)), parts(pair), parts(3))


if __name__ == "__main__":
    main()
