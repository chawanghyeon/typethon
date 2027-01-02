from typing import Self

from typethon import Raw, inout

from _cells import Cell
from _regex_code import (
    AGAIN,
    AGAIN_LAZY,
    ALL,
    ANY,
    AT,
    ATOMIC,
    BEGIN,
    BITS,
    BOUNDARY,
    BOUNDARY_ASCII,
    END,
    END_LINE,
    IF,
    INSIDE,
    INSIDE_ASCII,
    ITEMS,
    JUMP,
    LEAVE,
    LINE_BEGIN,
    LOOK,
    LOOP,
    MARK,
    MATCH,
    NEVER,
    REF,
    RUN,
    RUN_ALL,
    RUN_LAZY,
    SEEN,
    SET,
    SPLIT,
    TEXT,
    Program,
    in_category,
    letter_lower,
)
from _regex_tree import Template

__all__ = ["Machine", "add_part", "letters_in"]

OTHER = 0
GREEDY = 1
LAZY = 2
AGAIN_LATER = 3
KEPT = 4
LOOKED = 5
DENIED = 6

FRAME = 5
FREE_STEPS = 4096
MOST_SEEN = 1 << 31

SEARCH = 0
START = 1
WHOLE = 2


def letters_in(text: str, start: int, stop: int) -> int: ...


def add_part(maker: inout[TextMaker], text: str, start: int, stop: int) -> None:
    size = stop - start
    if size <= 0:
        return
    maker.reserve(size)
    raw_text_fill(maker.text, maker.size, text, start, size)
    maker.size += size
    maker.letters += letters_in(text, start, stop)


class Machine:
    def __init__(self, cell: Cell[Program], text: str, size: int) -> None:
        program = raw_at(cell.spot, 0)
        self.cell: Cell[Program] = cell
        self.program: Raw[Program] = cell.spot
        self.text: str = text
        self.size: int = size
        self.is_text: bool = program.is_text and raw_text_bytes(text) != raw_text_letters(text)
        self.is_linear: bool = False
        self.loops: int = 2 * len(program.names) + 1
        self.width: int = self.loops + 2 * program.loops
        self.slots: Raw[int] = raw_new(self.width)
        self.frames: Raw[int] = raw_none()
        self.framed: int = 0
        self.frame_room: int = 0
        self.undos: Raw[int] = raw_none()
        self.undone: int = 0
        self.undo_room: int = 0
        self.barrier: int = -1
        self.steps: int = FREE_STEPS + len(program.code) * (size + 1) if len(program.linear) > 0 else -1
        self.seen: Raw[int] = raw_none()
        self.seen_from: int = 0
        self.seen_to: int = -1

    @inner
    def __del__(self: inout[Self]) -> None:
        raw_free(self.slots)
        raw_free(self.frames)
        raw_free(self.undos)
        raw_free(self.seen)

    def push(self: inout[Self], kind: int, pc: int, pos: int, more: int) -> None:
        if self.framed == self.frame_room:
            self.grow_frames()
        at = self.framed * FRAME
        raw_put(self.frames, at, kind)
        raw_put(self.frames, at + 1, pc)
        raw_put(self.frames, at + 2, pos)
        raw_put(self.frames, at + 3, more)
        raw_put(self.frames, at + 4, self.undone)
        self.framed += 1

    @rare
    def grow_frames(self: inout[Self]) -> None:
        self.frame_room = max(16, 2 * self.frame_room)
        self.frames = raw_grown(self.frames, self.frame_room * FRAME)

    @rare
    def grow_undos(self: inout[Self]) -> None:
        self.undo_room = max(16, 2 * self.undo_room)
        self.undos = raw_grown(self.undos, self.undo_room * 2)

    def put(self: inout[Self], slot: int, value: int) -> None:
        if self.framed > 0:
            if self.undone == self.undo_room:
                self.grow_undos()
            raw_put(self.undos, self.undone * 2, slot)
            raw_put(self.undos, self.undone * 2 + 1, raw_at(self.slots, slot))
            self.undone += 1
        raw_put(self.slots, slot, value)

    def undo(self: inout[Self], to: int) -> None:
        while self.undone > to:
            self.undone -= 1
            at = self.undone * 2
            raw_put(self.slots, raw_at(self.undos, at), raw_at(self.undos, at + 1))

    def wide(self, pos: int) -> tuple[int, int]:
        text = self.text
        lead = raw_text_byte(text, pos)
        second = raw_text_byte(text, pos + 1) & 63
        if lead < 224:
            return (lead & 31) << 6 | second, 2
        third = raw_text_byte(text, pos + 2) & 63
        if lead < 240:
            return (lead & 15) << 12 | second << 6 | third, 3
        return (lead & 7) << 18 | second << 12 | third << 6 | raw_text_byte(text, pos + 3) & 63, 4

    def letter(self, pos: int) -> int:
        byte = raw_text_byte(self.text, pos)
        return byte if byte < 128 or not self.is_text else self.wide(pos)[0]

    def before(self, pos: int) -> int:
        pos -= 1
        while self.is_text and raw_text_byte(self.text, pos) & 192 == 128:
            pos -= 1
        return pos

    def one(self, code: Raw[int], at: int, pos: int) -> int:
        if pos >= self.size:
            return -1
        byte = raw_text_byte(self.text, pos)
        kind = raw_at(code, at)
        letter = byte
        width = 1
        if byte >= 128 and self.is_text:
            letter, width = self.wide(pos)
        if kind == SET:
            if letter < 256:
                return pos + width if raw_at(code, at + BITS + (letter >> 5)) >> (letter & 31) & 1 == 1 else -1
            return pos + width if self.among(code, at, letter) else -1
        return pos + width if kind == ALL or byte != 10 else -1

    def among(self, code: Raw[int], at: int, letter: int) -> bool:
        found = False
        for k in range(raw_at(code, at + 2)):
            item = at + ITEMS + 3 * k
            low = raw_at(code, item + 1)
            high = raw_at(code, item + 2)
            if in_category(low, letter, high == 1) if raw_at(code, item) == 1 else low <= letter <= high:
                found = True
                break
        return found != (raw_at(code, at + 1) == 1)

    def many(self, code: Raw[int], at: int, pos: int, most: int) -> int:
        text = self.text
        size = self.size
        kind = raw_at(code, at)
        end = size if most < 0 or most > size - pos else pos + most
        if kind == SET:
            bits = at + BITS
            while pos < end:
                byte = raw_text_byte(text, pos)
                if byte >= 128 and self.is_text or raw_at(code, bits + (byte >> 5)) >> (byte & 31) & 1 == 0:
                    break
                pos += 1
        elif kind == ANY:
            is_any = most < 0 or not self.is_text
            while pos < end and raw_text_byte(text, pos) != 10 and (is_any or raw_text_byte(text, pos) < 128):
                pos += 1
        elif most < 0 or not self.is_text:
            pos = end
        else:
            while pos < end and raw_text_byte(text, pos) < 128:
                pos += 1
        return pos

    def run_of(self, code: Raw[int], at: int, pos: int, most: int) -> tuple[int, int]:
        start = pos
        pos = self.many(code, at, pos, most)
        count = pos - start
        if not self.is_text or pos == self.size or raw_text_byte(self.text, pos) < 128:
            return pos, count
        while most < 0 or count < most:
            after = self.one(code, at, pos)
            if after < 0:
                break
            pos = after
            count += 1
        return pos, count

    def stands(self, kind: int, pos: int) -> bool:
        size = self.size
        if kind == BEGIN:
            return pos == 0
        if kind == END:
            return pos == size
        if kind == END_LINE:
            return pos == size or pos + 1 == size and raw_text_byte(self.text, pos) == 10
        if kind == LINE_BEGIN:
            return pos == 0 or raw_text_byte(self.text, pos - 1) == 10
        if kind < BOUNDARY:
            return pos == size or raw_text_byte(self.text, pos) == 10
        is_ascii = kind >= BOUNDARY_ASCII
        was = pos > 0 and in_category(4, self.letter(self.before(pos)), is_ascii)
        is_word = pos < size and in_category(4, self.letter(pos), is_ascii)
        return (was == is_word) == (kind == INSIDE or kind == INSIDE_ASCII)

    def referred(self, group: int, how: int, pos: int) -> int:
        start = raw_at(self.slots, 2 * group)
        stop = raw_at(self.slots, 2 * group + 1)
        if start < 0 or stop < start:
            return -1
        while start < stop:
            if pos >= self.size:
                return -1
            left = self.letter(start)
            right = self.letter(pos)
            if left != right and (how == 0 or lowered(left, how) != lowered(right, how)):
                return -1
            start += self.wide(start)[1] if self.is_text and left >= 128 else 1
            pos += self.wide(pos)[1] if self.is_text and right >= 128 else 1
        return pos

    def is_new(self: inout[Self], code: Raw[int], pc: int, pos: int) -> bool:
        state = 0
        for k in range(raw_at(code, pc + 2)):
            at = self.loops + 2 * raw_at(code, pc + 3 + 3 * k)
            most = raw_at(code, pc + 4 + 3 * k)
            state = state * (most + 1) + min(raw_at(self.slots, at) + 1, most)
            if raw_at(code, pc + 5 + 3 * k) == 1:
                state = 2 * state + (1 if raw_at(self.slots, at + 1) == pos else 0)
        place = pos * raw_at(self.program, 0).states + raw_at(code, pc + 1) + state
        word = raw_at(self.seen, place >> 5)
        bit = 1 << (place & 31)
        if word & bit != 0:
            return False
        raw_put(self.seen, place >> 5, word | bit)
        self.seen_to = max(self.seen_to, pos)
        return True

    def forget(self: inout[Self], start: int) -> None:
        if not self.is_linear:
            return
        states = raw_at(self.program, 0).states
        for at in range(self.seen_from * states >> 5, ((self.seen_to + 1) * states >> 5) + 1):
            raw_put(self.seen, at, 0)
        self.seen_from = start
        self.seen_to = start

    @rare
    def turn(self: inout[Self], start: int) -> None:
        self.steps = -1
        states = raw_at(self.program, 0).states
        if states > MOST_SEEN // (self.size + 1):
            return
        words = (states * (self.size + 1) >> 5) + 2
        self.seen = raw_new(words)
        for at in range(words):
            raw_put(self.seen, at, 0)
        self.is_linear = True
        self.seen_from = start
        self.seen_to = start
        self.width = self.loops + 2 * raw_at(self.program, 0).linear_loops
        raw_free(self.slots)
        self.slots = raw_new(self.width)

    def retry(self: inout[Self], code: Raw[int]) -> tuple[int, int]:
        while self.framed > 0:
            at = (self.framed - 1) * FRAME
            frames = self.frames
            kind = raw_at(frames, at)
            pc = raw_at(frames, at + 1)
            pos = raw_at(frames, at + 2)
            more = raw_at(frames, at + 3)
            self.undo(raw_at(frames, at + 4))
            if kind == OTHER:
                self.framed -= 1
                return pc, pos
            if kind == GREEDY:
                pos = self.given_back(code, pc, self.before(pos), more)
                if pos <= more:
                    self.framed -= 1
                raw_put(frames, at + 2, pos)
                if pos >= more:
                    return pc, pos
            elif kind == LAZY:
                after = self.one(code, pc + 4, pos)
                if after < 0 or more == 1:
                    self.framed -= 1
                raw_put(frames, at + 2, after)
                raw_put(frames, at + 3, more - 1)
                if after >= 0:
                    return raw_at(code, pc + 3), after
            elif kind == AGAIN_LATER:
                self.framed -= 1
                loop = self.loops + 2 * raw_at(code, pc + 1)
                high = raw_at(code, pc + 3)
                if (high < 0 or more < high) and pos != raw_at(self.slots, loop + 1):
                    self.put(loop, more)
                    self.put(loop + 1, pos)
                    return raw_at(code, pc + 4), pos
            else:
                self.framed -= 1
                self.barrier = more
                if kind == DENIED:
                    return pc, pos
        return -1, 0

    def given_back(self, code: Raw[int], pc: int, pos: int, least: int) -> int:
        if raw_at(code, pc) != TEXT:
            return pos
        text = self.text
        wanted = raw_at(code, pc + 2)
        while pos >= least and (pos >= self.size or raw_text_byte(text, pos) != wanted):
            pos -= 1
        return pos

    def leave(self: inout[Self], pos: int) -> int:
        at = self.barrier * FRAME
        kind = raw_at(self.frames, at)
        self.framed = self.barrier
        self.barrier = raw_at(self.frames, at + 3)
        if kind == DENIED:
            self.undo(raw_at(self.frames, at + 4))
            return -1
        return raw_at(self.frames, at + 2) if kind == LOOKED else pos

    def looked(self: inout[Self], code: Raw[int], pc: int, pos: int) -> int:
        start = pos
        for _ in range(raw_at(code, pc + 2)):
            if start <= 0:
                return -1
            start = self.before(start)
        is_denied = raw_at(code, pc + 1) == 1
        self.push(DENIED if is_denied else LOOKED, raw_at(code, pc + 3), pos, self.barrier)
        self.barrier = self.framed - 1
        return start

    def again(self: inout[Self], code: Raw[int], pc: int, pos: int) -> int:
        loop = self.loops + 2 * raw_at(code, pc + 1)
        count = raw_at(self.slots, loop) + 1
        high = raw_at(code, pc + 3)
        if count < raw_at(code, pc + 2):
            self.put(loop, count)
            return raw_at(code, pc + 4)
        if raw_at(code, pc) == AGAIN_LAZY:
            self.push(AGAIN_LATER, pc, pos, count)
        elif (high < 0 or count < high) and pos != raw_at(self.slots, loop + 1):
            self.push(OTHER, pc + 5, pos, 0)
            self.put(loop, count)
            self.put(loop + 1, pos)
            return raw_at(code, pc + 4)
        return pc + 5

    def ran(self: inout[Self], code: Raw[int], pc: int, pos: int) -> int:
        kind = raw_at(code, pc)
        low = raw_at(code, pc + 1)
        high = raw_at(code, pc + 2)
        after = raw_at(code, pc + 3)
        least = pos
        if kind == RUN_LAZY or low > (1 if kind == RUN_ALL else 0):
            least, count = self.run_of(code, pc + 4, pos, low)
            if count < low:
                return -1
            if kind == RUN_LAZY:
                if high != low:
                    self.push(LAZY, pc, least, high - low if high >= 0 else -1)
                return least
            high = high - low if high >= 0 else -1
            low = 0
        last, count = self.run_of(code, pc + 4, least, high)
        if count < low:
            return -1
        if kind == RUN and last > least:
            self.push(GREEDY, after, last, least)
        return last

    def go(self: inout[Self], start: int, must: bool, whole: bool) -> int:
        slots = self.slots
        for at in range(self.width):
            raw_put(slots, at, -1)
        self.framed = 0
        self.undone = 0
        self.barrier = -1
        program = raw_at(self.program, 0)
        code = program.linear.items if self.is_linear else program.code.items
        text = self.text
        size = self.size
        pc = 0
        pos = start
        while True:
            kind = raw_at(code, pc)
            if kind == TEXT:
                count = raw_at(code, pc + 1)
                after = pos + count if pos + count <= size else -1
                if after >= 0:
                    for at in range(count):
                        if raw_text_byte(text, pos + at) != raw_at(code, pc + 2 + at):
                            after = -1
                            break
                pos = after
                pc += 2 + count
            elif kind == MARK:
                slot = raw_at(code, pc + 1)
                self.put(slot, pos)
                if slot & 1 == 1:
                    self.put(self.loops - 1, slot >> 1)
                pc += 2
            elif RUN <= kind <= RUN_ALL:
                pos = self.ran(code, pc, pos)
                pc = raw_at(code, pc + 3)
            elif kind == SET:
                pos = self.one(code, pc, pos)
                pc += ITEMS + 3 * raw_at(code, pc + 2)
            elif kind == SPLIT:
                self.push(OTHER, raw_at(code, pc + 2), pos, 0)
                pc = raw_at(code, pc + 1)
            elif kind == JUMP:
                pc = raw_at(code, pc + 1)
            elif kind == AGAIN or kind == AGAIN_LAZY:
                pc = self.again(code, pc, pos)
            elif kind == LOOP:
                loop = self.loops + 2 * raw_at(code, pc + 1)
                self.put(loop, -1)
                self.put(loop + 1, -1)
                pc = raw_at(code, pc + 4)
            elif kind == SEEN:
                if self.is_new(code, pc, pos):
                    pc += 3 + 3 * raw_at(code, pc + 2)
                else:
                    pos = -1
            elif kind == AT:
                if not self.stands(raw_at(code, pc + 1), pos):
                    pos = -1
                pc += 2
            elif kind == MATCH:
                if not (whole and pos != size) and not (must and pos == start):
                    raw_put(self.slots, 0, start)
                    raw_put(self.slots, 1, pos)
                    return 1
                pos = -1
            elif kind == ANY or kind == ALL:
                pos = self.one(code, pc, pos)
                pc += 1
            else:
                pc, pos = self.rest(code, pc, pos)
            if pos < 0:
                if self.steps >= 0:
                    self.steps -= 1
                    if self.steps < 0:
                        return -1
                pc, pos = self.retry(code)
                if pc < 0:
                    return 0

    def rest(self: inout[Self], code: Raw[int], pc: int, pos: int) -> tuple[int, int]:
        kind = raw_at(code, pc)
        if kind == REF:
            return pc + 3, self.referred(raw_at(code, pc + 1), raw_at(code, pc + 2), pos)
        if kind == IF:
            group = raw_at(code, pc + 1)
            is_held = 0 <= raw_at(self.slots, 2 * group) <= raw_at(self.slots, 2 * group + 1)
            return (pc + 3 if is_held else raw_at(code, pc + 2)), pos
        if kind == LOOK:
            start = self.looked(code, pc, pos)
            if start < 0 and raw_at(code, pc + 1) == 1:
                return raw_at(code, pc + 3), pos
            return pc + 4, start
        if kind == ATOMIC:
            self.push(KEPT, pc, pos, self.barrier)
            self.barrier = self.framed - 1
            return pc + 1, pos
        if kind == LEAVE:
            return pc + 1, self.leave(pos)
        return pc, -1

    def tried(self: inout[Self], start: int, must: bool, whole: bool) -> bool:
        found = self.go(start, must, whole)
        if found < 0:
            self.turn(start)
            found = self.go(start, must, whole)
        return found == 1

    def next_start(self, start: int) -> int:
        prefix = raw_at(self.program, 0).prefix
        if raw_text_bytes(prefix) > 1:
            found = byte_seek(self.text, prefix, start)
            return found if 0 <= found < self.size else self.size
        starts = raw_at(self.program, 0).starts.items
        text = self.text
        size = self.size
        while start < size:
            byte = raw_text_byte(text, start)
            if raw_at(starts, byte >> 5) >> (byte & 31) & 1 == 1:
                break
            start += 1
        return start

    def search(self: inout[Self], start: int, must: bool) -> bool:
        self.forget(start)
        first = start
        is_filtered = raw_at(self.program, 0).is_filtered
        while start <= self.size:
            if is_filtered:
                start = self.next_start(start)
                if start >= self.size:
                    return False
            if self.tried(start, must and start == first, False):
                return True
            if raw_at(self.program, 0).is_first:
                return False
            start += 1
            while self.is_text and start < self.size and raw_text_byte(self.text, start) & 192 == 128:
                start += 1
        return False


    def taken(self, start: int, size: int) -> Raw[int]:
        count = self.loops - 1
        made: Raw[int] = raw_new(count + 4)
        raw_put(made, 0, 1)
        raw_put(made, 1, start)
        raw_put(made, 2, size)
        raw_put(made, 3, raw_at(self.slots, count))
        for at in range(count):
            raw_put(made, at + 4, raw_at(self.slots, at))
        return made

    def fill(self, template: Template, maker: inout[TextMaker]) -> None:
        maker.add(template.texts[0])
        for at, group in enumerate(template.groups):
            add_part(maker, self.text, raw_at(self.slots, 2 * group), raw_at(self.slots, 2 * group + 1))
            maker.add(template.texts[at + 1])


def lowered(letter: int, how: int) -> int:
    if letter < 128 or how == 1:
        return letter + 32 if 65 <= letter <= 90 else letter
    return letter_lower(letter)
