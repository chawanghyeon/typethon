IMPORTS = "import sys\nfrom dataclasses import dataclass\n"
TOKEN = "@@PROG@@"
VALUE = "@@VALUE"
SHOWN = "@@SHOWN"
TEXT = "@@TEXT"
MADE = "@@MADE@@"
TABLES = ("_argp_actions", "_argp_parsers")

TYPES = r"""
class _argp_ArgumentTypeError(Exception):
    pass


@dataclass
class _argp_Part:
    kind: int
    text: str
    indent: int
    longest: int
    head: str
    value: int
    options: list[str]
    positionals: list[str]
    place: int
    width: int


@dataclass
class _argp_Action:
    parser: int
    options: list[str]
    kind: int
    nargs: int
    required: bool
    name: str
    conv: int
    type_name: str
    choices_text: str
    has_choices: bool
    choice_texts: list[str]
    choice_ints: list[int]
    choice_floats: list[float]
    chars: list[str]
    lows: list[int]
    highs: list[int]
    words: list[str]
    targets: list[int]
    parts: list[_argp_Part]


@dataclass
class _argp_Parser:
    prog: str
    usages: int
    parts: list[_argp_Part]
    actions: list[int]
    positionals: list[int]
    words: list[str]
    owners: list[int]
    groups: list[list[int]]
    group_required: list[bool]
    group_names: list[str]
    negatives: bool
    abbrev: bool


@dataclass
class _argp_Hit:
    kind: int
    action: int
    option: str
    sep: str
    has_arg: bool
    arg: str


class _argp_Run:
    def __init__(self, count: int, prog: str) -> None:
        self.seen: list[int] = []
        self.occ: list[list[list[str]]] = []
        self.last: list[str] = []
        self.turn: int = 0
        self.order: list[int] = []
        for i in range(count):
            row: list[list[str]] = []
            self.seen.append(0)
            self.occ.append(row)
            self.last.append("")
            self.order.append(0)
        self.prog: str = prog@@MADE@@


class _argp_Scan:
    def __init__(self, parser: int, argv: list[str], positionals: list[int]) -> None:
        self.parser: int = parser
        self.argv: list[str] = [a for a in argv]
        self.positionals: list[int] = [a for a in positionals]
        self.pattern: str = ""
        self.hits: list[_argp_Hit] = []
        self.hit_at: list[int] = []
        self.extras: list[str] = []
        self.pending: list[str] = []
        self.nondefault: list[int] = []


class _argp_Cluster:
    def __init__(self, hit: _argp_Hit) -> None:
        self.action: int = hit.action
        self.option: str = hit.option
        self.sep: str = hit.sep
        self.has_arg: bool = hit.has_arg
        self.arg: str = hit.arg
        self.acts: list[int] = []
        self.args: list[list[str]] = []
        self.options: list[str] = []
        self.stop: int = 0

    def push(self: inout[Self], args: own[list[str]]) -> None:
        self.acts.append(self.action)
        self.args.append(args)
        self.options.append(self.option)

    def drop_first(self: inout[Self]) -> None:
        self.arg = self.arg[1:]
        if self.arg == "":
            self.has_arg = False
            self.sep = ""
        elif self.arg[0] == "=":
            self.sep = "="
            self.arg = self.arg[1:]
        else:
            self.sep = ""


class _argp_Matcher:
    def __init__(self, pattern: str) -> None:
        self.pattern: str = pattern
        self.chars: list[str] = []
        self.lows: list[int] = []
        self.highs: list[int] = []
        self.ends: list[int] = []
        self.sizes: list[int] = []

    def add(self: inout[Self], action: int) -> None:
        spec = _argp_actions[action]
        for i in range(len(spec.chars)):
            self.chars.append(spec.chars[i])
            self.lows.append(spec.lows[i])
            self.highs.append(spec.highs[i])
            self.ends.append(0)
        self.sizes.append(len(spec.chars))

    def longest(self, t: int, pos: int) -> int:
        n = 0
        limit = self.highs[t]
        while pos + n < len(self.pattern) and (limit < 0 or n < limit) and self.pattern[pos + n] in self.chars[t]:
            n += 1
        return n

    def fit(self: inout[Self], t: int, pos: int) -> bool:
        if t == len(self.chars):
            return True
        n = self.longest(t, pos)
        while n >= self.lows[t]:
            if self.fit(t + 1, pos + n):
                self.ends[t] = pos + n
                return True
            n -= 1
        return False

    def lengths(self) -> list[int]:
        out: list[int] = []
        token = 0
        before = 0
        for size in self.sizes:
            if size == 0:
                out.append(0)
            else:
                token += size
                out.append(self.ends[token - 1] - before)
                before = self.ends[token - 1]
        return out
"""

ERRORS = r"""
def _argp_text(text: str, prog: str) -> str:
    return _argp_values(text.replace("@@PROG@@", prog))


def _argp_usage(parser: int, prog: str) -> str:
    info = _argp_parsers[parser]
    return _argp_page(info.parts, info.usages, prog)


def _argp_help(parser: int, prog: str) -> str:
    info = _argp_parsers[parser]
    return _argp_page(info.parts, len(info.parts), prog)


def _argp_prog_of(parser: int) -> str:
    return _argp_text(_argp_parsers[parser].prog, _argp_program(parser))


def _argp_usual_error(parser: int, message: str) -> NoReturn:
    sys.stderr.write(_argp_help_of(parser, True))
    sys.stderr.write(_argp_prog_of(parser) + ": error: " + message + "\n")
    sys.exit(2)


def _argp_arg_error(parser: int, action: int, message: str) -> NoReturn:
    _argp_fail(parser, "argument " + _argp_actions[action].name + ": " + message)


def _argp_exit(status: int, message: str | None) -> NoReturn:
    if message is not None:
        sys.stderr.write(message)
    sys.exit(status)


def _argp_not_chosen(name: str) -> NoReturn:
    raise AttributeError("'Namespace' object has no attribute '" + name + "'")


def _argp_argv(argv: list[str] | None) -> list[str]:
    return sys.argv[1:] if argv is None else argv.copy()


def _argp_print_help(parser: int) -> None:
    sys.stdout.write(_argp_help(parser, _argp_program(parser)))


def _argp_print_usage(parser: int) -> None:
    sys.stdout.write(_argp_usage(parser, _argp_program(parser)))


def _argp_help_of(parser: int, usage: bool) -> str:
    if usage:
        return _argp_usage(parser, _argp_program(parser))
    return _argp_help(parser, _argp_program(parser))


def _argp_nargs_error(nargs: int) -> str:
    if nargs == -1:
        return "expected one argument"
    if nargs == -2:
        return "expected at most one argument"
    if nargs == -4:
        return "expected at least one argument"
    if nargs == 1:
        return "expected 1 argument"
    return "expected " + str(nargs) + " arguments"


def _argp_index_of(words: list[str], word: str) -> int:
    for i in range(len(words)):
        if words[i] == word:
            return i
    return -1


def _argp_index_of_int(values: list[int], value: int) -> int:
    for i in range(len(values)):
        if values[i] == value:
            return i
    return -1
"""

OPTIONS = r"""
def _argp_is_negative_number(arg: str) -> bool:
    if len(arg) < 2 or arg[0] != "-":
        return False
    rest = arg[1:]
    cut = rest.find(".")
    if cut < 0:
        return rest.isdecimal()
    return (cut == 0 or rest[:cut].isdecimal()) and rest[cut + 1 :].isdecimal()


def _argp_option_tuples(info: _argp_Parser, arg: str) -> list[int]:
    found: list[int] = []
    if arg[1] == "-":
        if info.abbrev:
            cut = arg.find("=")
            prefix = arg
            if cut >= 0:
                prefix = arg[:cut]
            for k in range(len(info.words)):
                if info.words[k].startswith(prefix):
                    found.append(2 * k)
        return found
    short = arg[:2]
    for k in range(len(info.words)):
        if info.words[k] == short:
            found.append(2 * k + 1)
        elif info.words[k].startswith(arg):
            found.append(2 * k)
    return found


def _argp_make_hit(info: _argp_Parser, arg: str, enc: int) -> _argp_Hit:
    k = enc // 2
    owner = info.owners[k]
    option = info.words[k]
    if enc % 2 == 1:
        return _argp_Hit(1, owner, option, "", True, arg[2:])
    if arg[1] == "-":
        cut = arg.find("=")
        if cut >= 0:
            return _argp_Hit(1, owner, option, "=", True, arg[cut + 1 :])
    return _argp_Hit(1, owner, option, "", False, "")


def _argp_parse_optional(run: _argp_Run, parser: int, arg: str) -> _argp_Hit:
    if arg == "" or arg[0] != "-":
        return _argp_Hit(0, -1, "", "", False, "")
    info = _argp_parsers[parser]
    k = _argp_index_of(info.words, arg)
    if k >= 0:
        return _argp_Hit(1, info.owners[k], arg, "", False, "")
    if len(arg) == 1:
        return _argp_Hit(0, -1, "", "", False, "")
    cut = arg.find("=")
    if cut >= 0:
        k = _argp_index_of(info.words, arg[:cut])
        if k >= 0:
            return _argp_Hit(1, info.owners[k], arg[:cut], "=", True, arg[cut + 1 :])
    found = _argp_option_tuples(info, arg)
    if len(found) > 1:
        names = ", ".join([info.words[e // 2] for e in found])
        _argp_fail(parser, "ambiguous option: " + arg + " could match " + names)
    if len(found) == 1:
        return _argp_make_hit(info, arg, found[0])
    if (_argp_is_negative_number(arg) and not info.negatives) or " " in arg:
        return _argp_Hit(0, -1, "", "", False, "")
    return _argp_Hit(1, -1, arg, "", False, "")


def _argp_classify(run: _argp_Run, scan: inout[_argp_Scan]) -> None:
    parts: list[str] = []
    after = False
    for i in range(len(scan.argv)):
        arg = scan.argv[i]
        if after:
            parts.append("A")
        elif arg == "--":
            parts.append("-")
            after = True
        else:
            hit = _argp_parse_optional(run, scan.parser, arg)
            if hit.kind == 0:
                parts.append("A")
            else:
                parts.append("O")
                scan.hit_at.append(i)
                scan.hits.append(hit)
    scan.pattern = "".join(parts)


def _argp_match_argument(run: _argp_Run, parser: int, action: int, pattern: str) -> int:
    m = _argp_Matcher(pattern)
    m.add(action)
    if not m.fit(0, 0):
        _argp_arg_error(parser, action, _argp_nargs_error(_argp_actions[action].nargs))
        return 0
    return m.lengths()[0]


def _argp_match_partial(actions: list[int], pattern: str) -> list[int]:
    for count in range(len(actions), 0, -1):
        m = _argp_Matcher(pattern)
        for j in range(count):
            m.add(actions[j])
        if m.fit(0, 0):
            return m.lengths()
    return []
"""

VALUES = r"""
def _argp_converts(conv: int, text: str) -> bool:
    try:
        if conv == 1:
            value = int(text)
        elif conv == 2:
            number = float(text)
    except (ValueError, OverflowError):
        return False
    return True


def _argp_shown(spec: _argp_Action, text: str) -> str:
    if spec.conv == 1:
        return str(int(text))
    if spec.conv == 2:
        return repr(float(text))
    return repr(text)


def _argp_chosen(spec: _argp_Action, text: str) -> bool:
    if not spec.has_choices:
        return True
    if spec.conv == 1:
        return int(text) in spec.choice_ints
    if spec.conv == 2:
        value = float(text)
        return any(choice == value for choice in spec.choice_floats)
    return text in spec.choice_texts


def _argp_check(run: _argp_Run, parser: int, action: int, text: str, choose: bool) -> None:
    spec = _argp_actions[action]
    if not _argp_converts(spec.conv, text):
        _argp_arg_error(parser, action, "invalid " + spec.type_name + " value: " + repr(text))
    elif choose and not _argp_chosen(spec, text):
        shown = _argp_shown(spec, text)
        _argp_arg_error(parser, action, "invalid choice: " + shown + " (choose from " + spec.choices_text + ")")


def _argp_checked(run: _argp_Run, parser: int, action: int, text: str) -> str:
    _argp_check(run, parser, action, text, False)
    return text


def _argp_validate(run: _argp_Run, parser: int, action: int, given: list[str]) -> None:
    nargs = _argp_actions[action].nargs
    for i in range(len(given)):
        _argp_check(run, parser, action, given[i], nargs != -6 and (nargs != -5 or i == 0))


def _argp_given(spec: _argp_Action, texts: list[str]) -> list[str]:
    out: list[str] = []
    strip = len(spec.options) == 0 and spec.nargs != -5 and spec.nargs != -6
    dropped = False
    for t in texts:
        if strip and not dropped and t == "--":
            dropped = True
        else:
            out.append(t)
    return out


def _argp_exclude(run: _argp_Run, scan: inout[_argp_Scan], action: int) -> None:
    info = _argp_parsers[scan.parser]
    scan.nondefault.append(action)
    for g in info.groups:
        if action in g:
            for other in g:
                if other != action and other in scan.nondefault:
                    message = "not allowed with argument " + _argp_actions[other].name
                    _argp_arg_error(scan.parser, action, message)


def _argp_subparse(run: inout[_argp_Run], scan: inout[_argp_Scan], action: int, given: list[str]) -> None:
    spec = _argp_actions[action]
    name = given[0]
    row = [name]
    run.occ[action].append(row)
    rest = given[1:]
    target = spec.targets[_argp_index_of(spec.words, name)]
    more = _argp_parse_known(run, target, rest)
    for item in more:
        scan.pending.append(item)


def _argp_take_action(
    run: inout[_argp_Run], scan: inout[_argp_Scan], action: int, texts: list[str], option: str
) -> None:
    spec = _argp_actions[action]
    given = _argp_given(spec, texts)
    _argp_validate(run, scan.parser, action, given)
    _argp_typed(run, action, given)
    run.seen[action] += 1
    run.turn += 1
    run.order[action] = run.turn
    if not (len(spec.options) == 0 and spec.nargs == -2 and len(given) == 0):
        _argp_exclude(run, scan, action)
    if spec.kind == 3:
        sys.stdout.write(_argp_help(scan.parser, run.prog))
        sys.exit(0)
    if spec.kind == 4:
        sys.stdout.write(_argp_page(spec.parts, len(spec.parts), run.prog))
        sys.exit(0)
    if spec.kind == 6:
        _argp_subparse(run, scan, action, given)
        return
    run.occ[action].append(given)
    run.last[action] = option
"""

SCAN = r"""
def _argp_more_flags(run: _argp_Run, scan: inout[_argp_Scan], c: inout[_argp_Cluster], start: int) -> bool:
    parser = scan.parser
    if c.sep != "" or c.arg[0] == "-":
        _argp_arg_error(parser, c.action, "ignored explicit argument " + repr(c.arg))
    c.push([])
    letter = c.option[0]
    c.option = letter + c.arg[0]
    found = _argp_index_of(_argp_parsers[parser].words, c.option)
    if found < 0:
        scan.extras.append(letter + c.arg)
        c.stop = start + 1
        return True
    c.action = _argp_parsers[parser].owners[found]
    c.drop_first()
    return False


def _argp_explicit_step(run: _argp_Run, scan: inout[_argp_Scan], c: inout[_argp_Cluster], start: int) -> bool:
    count = _argp_match_argument(run, scan.parser, c.action, "A")
    if count == 0 and c.option[1] != "-" and c.arg != "":
        return _argp_more_flags(run, scan, c, start)
    if count == 1:
        value = c.arg
        c.stop = start + 1
        c.push([value])
        return True
    _argp_arg_error(scan.parser, c.action, "ignored explicit argument " + repr(c.arg))
    return True


def _argp_plain_step(run: _argp_Run, scan: _argp_Scan, c: inout[_argp_Cluster], start: int) -> None:
    begin = start + 1
    count = _argp_match_argument(run, scan.parser, c.action, scan.pattern[begin:])
    c.stop = begin + count
    texts = scan.argv[begin : begin + count]
    c.push(texts)


def _argp_consume_optional(run: inout[_argp_Run], scan: inout[_argp_Scan], start: int) -> int:
    k = _argp_index_of_int(scan.hit_at, start)
    c = _argp_Cluster(scan.hits[k])
    while True:
        if c.action < 0:
            skipped = scan.argv[start]
            scan.extras.append(skipped)
            return start + 1
        if c.has_arg:
            if _argp_explicit_step(run, scan, c, start):
                break
        else:
            _argp_plain_step(run, scan, c, start)
            break
    for j in range(len(c.acts)):
        texts = [t for t in c.args[j]]
        _argp_take_action(run, scan, c.acts[j], texts, c.options[j])
    return c.stop


def _argp_consume_positionals(run: inout[_argp_Run], scan: inout[_argp_Scan], start: int) -> int:
    counts = _argp_match_partial(scan.positionals, scan.pattern[start:])
    pos = start
    for j in range(len(counts)):
        action = scan.positionals[j]
        texts = scan.argv[pos : pos + counts[j]]
        _argp_take_action(run, scan, action, texts, "")
        pos += counts[j]
    scan.positionals = scan.positionals[len(counts) :]
    return pos


def _argp_next_hit(hit_at: list[int], start: int) -> int:
    for at in hit_at:
        if at >= start:
            return at
    return -1


def _argp_step(run: inout[_argp_Run], scan: inout[_argp_Scan], start: int) -> int:
    next_at = _argp_next_hit(scan.hit_at, start)
    if start != next_at:
        end = _argp_consume_positionals(run, scan, start)
        if end > start:
            return end
    if _argp_index_of_int(scan.hit_at, start) < 0:
        for i in range(start, next_at):
            skipped = scan.argv[i]
            scan.extras.append(skipped)
        start = next_at
    return _argp_consume_optional(run, scan, start)


def _argp_finish(run: _argp_Run, scan: _argp_Scan) -> None:
    info = _argp_parsers[scan.parser]
    missing: list[str] = []
    for action in info.actions:
        if run.seen[action] == 0 and _argp_actions[action].required:
            missing.append(_argp_actions[action].name)
    if len(missing) > 0:
        _argp_fail(scan.parser, "the following arguments are required: " + ", ".join(missing))
    for g in range(len(info.groups)):
        used = False
        for action in info.groups[g]:
            if action in scan.nondefault:
                used = True
        if info.group_required[g] and not used:
            _argp_fail(scan.parser, "one of the arguments " + info.group_names[g] + " is required")


def _argp_parse_known(run: inout[_argp_Run], parser: int, argv: list[str]) -> list[str]:
    scan = _argp_Scan(parser, argv, _argp_parsers[parser].positionals)
    _argp_classify(run, scan)
    last = -1
    if len(scan.hit_at) > 0:
        last = scan.hit_at[len(scan.hit_at) - 1]
    start = 0
    while start <= last:
        start = _argp_step(run, scan, start)
    stop = _argp_consume_positionals(run, scan, start)
    for i in range(stop, len(scan.argv)):
        skipped = scan.argv[i]
        scan.extras.append(skipped)
    _argp_finish(run, scan)
    out = [e for e in scan.extras]
    for item in scan.pending:
        out.append(item)
    return out


def _argp_parse_args(run: inout[_argp_Run], parser: int, argv: list[str]) -> None:
    extras = _argp_parse_known(run, parser, argv)
    if len(extras) > 0:
        _argp_fail(parser, "unrecognized arguments: " + " ".join(extras))
"""

SOURCE = TYPES + ERRORS + OPTIONS + VALUES + SCAN
