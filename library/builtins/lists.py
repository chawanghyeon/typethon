from typing import Self

from typethon import borrow, inout, own

__all__ = ["list"]


class list[T]:
    def __init__(self) -> None:
        self.items: Raw[T] = raw_none()
        self.size: int = 0
        self.room: int = 0

    @inner
    def __del__(self: inout[Self]) -> None:
        self.clear()

    @inner
    def __copy__(self) -> list[T]:
        made: list[T] = list()
        made.reserve(self.size)
        for at in range(self.size):
            raw_put(made.items, at, raw_copy(raw_at(self.items, at)))
            made.size += 1
        return made

    def __len__(self) -> int:
        return self.size

    @rare
    @inner
    def reserve(self: inout[Self], wanted: int) -> None:
        if wanted <= self.room:
            return
        room = max(wanted, self.room * 2, 4)
        self.items = raw_grown(self.items, room)
        self.room = room

    def append(self: inout[Self], item: own[T]) -> None:
        if self.size == self.room:
            self.reserve(self.size + 1)
        raw_put(self.items, self.size, item)
        self.size += 1

    @inner
    def make_room(self: inout[Self], room: int) -> None:
        self.items = raw_new(room)
        self.room = room

    @inner
    def place(self: inout[Self], at: int, item: own[T]) -> None:
        raw_put(self.items, at, item)
        self.size = at + 1

    @inner
    def spots(self) -> int:
        return self.size

    @inner
    def next_spot(self, at: int) -> int:
        return at + 1 if at + 1 < self.size else -1

    @inner
    def at_spot(self, at: int) -> borrow[T]:
        return raw_at(self.items, at)

    @inner
    def place_of(self, at: int, text: str) -> int:
        place = at + self.size if at < 0 else at
        if place < 0 or place >= self.size:
            fail_index(text)
        return place

    def __getitem__(self, at: int) -> borrow[T]:
        return raw_at(self.items, self.place_of(at, "list index out of range"))

    def __setitem__(self: inout[Self], at: int, item: own[T]) -> None:
        place = self.place_of(at, "list assignment index out of range")
        before = raw_take(self.items, place)
        raw_put(self.items, place, item)

    def __delitem__(self: inout[Self], at: int) -> None:
        place = self.place_of(at, "list assignment index out of range")
        before = raw_take(self.items, place)
        self.close(place, 1)

    @inner
    def close(self: inout[Self], at: int, count: int) -> None:
        raw_move(self.items, at, at + count, self.size - at - count)
        self.size -= count

    def pop(self: inout[Self], at: int = -1) -> T:
        if self.size == 0:
            raise IndexError("pop from empty list")
        place = self.place_of(at, "pop index out of range")
        item = raw_take(self.items, place)
        self.close(place, 1)
        return item

    def insert(self: inout[Self], at: int, item: own[T]) -> None:
        place = max(at + self.size, 0) if at < 0 else min(at, self.size)
        self.reserve(self.size + 1)
        raw_move(self.items, place + 1, place, self.size - place)
        raw_put(self.items, place, item)
        self.size += 1

    def clear(self: inout[Self]) -> None:
        size = self.size
        items = self.items
        self.size = 0
        self.room = 0
        self.items = raw_none()
        for at in range(size - 1, -1, -1):
            raw_drop(items, at)
        raw_free(items)

    def reverse(self: inout[Self]) -> None:
        low = 0
        high = self.size - 1
        while low < high:
            item = raw_take(self.items, low)
            raw_move(self.items, low, high, 1)
            raw_put(self.items, high, item)
            low += 1
            high -= 1

    @inner
    def find(self, item: T, start: int) -> int:
        for at in range(start, self.size):
            if raw_same(raw_at(self.items, at), item):
                return at
        return -1

    def __contains__(self, item: T) -> bool:
        return self.find(item, 0) >= 0

    def count(self, item: T) -> int:
        found = 0
        for at in range(self.size):
            if raw_same(raw_at(self.items, at), item):
                found += 1
        return found

    def index(self, item: T, start: int = 0, stop: int = 9223372036854775807) -> int:
        first = max(start + self.size, 0) if start < 0 else start
        last = stop + self.size if stop < 0 else stop
        at = self.find(item, first)
        if at < 0 or at >= last:
            raise ValueError(f"{item!r} is not in list")
        return at

    def remove(self: inout[Self], item: T) -> None:
        at = self.find(item, 0)
        if at < 0:
            raise ValueError("list.remove(x): x not in list")
        before = raw_take(self.items, at)
        self.close(at, 1)

    def copy(self) -> list[T]:
        return self.__copy__()

    @shares
    def extend(self: inout[Self], other: list[T]) -> None:
        self.reserve(self.size + other.size)
        for at in range(other.size):
            self.append(raw_at(other.items, at))

    @inner
    def own_extend(self: inout[Self], other: own[list[T]]) -> None:
        self.reserve(self.size + other.size)
        raw_send(self.items, self.size, other.items, 0, other.size)
        self.size += other.size
        other.size = 0

    @shares
    def __iadd__(self: inout[Self], other: list[T]) -> None:
        self.extend(other)

    @inner
    def own___iadd__(self: inout[Self], other: own[list[T]]) -> None:
        self.own_extend(other)

    @shares
    def __add__(self, other: list[T]) -> list[T]:
        made: list[T] = list()
        made.reserve(self.size + other.size)
        made.extend(self)
        made.extend(other)
        return made

    @inner
    def own___add__(self: own[Self], other: own[list[T]]) -> list[T]:
        self.own_extend(other)
        return self

    @shares
    def __mul__(self, count: int) -> list[T]:
        made: list[T] = list()
        if count <= 0 or self.size == 0:
            return made
        made.reserve(self.size * count)
        for _ in range(count):
            made.extend(self)
        return made

    @shares
    def __rmul__(self, count: int) -> list[T]:
        return self * count

    @inner
    @shares
    def __slice__(self, start: int | None, stop: int | None, step: int | None) -> list[T]:
        by = slice_step(step)
        at = slice_start(start, by, self.size)
        made: list[T] = list()
        for _ in range(slice_count(at, slice_stop(stop, by, self.size), by)):
            made.append(raw_at(self.items, at))
            at += by
        return made

    @inner
    def own___slice__(self: own[Self], start: int | None, stop: int | None, step: int | None) -> list[T]:
        by = slice_step(step)
        at = slice_start(start, by, self.size)
        count = slice_count(at, slice_stop(stop, by, self.size), by)
        made: list[T] = list()
        made.reserve(count)
        for number in range(count):
            raw_send(made.items, number, self.items, at + number * by, 1)
        made.size = count
        left = 0
        for place in range(self.size):
            number = (place - at) // by
            if number < 0 or number >= count or at + number * by != place:
                raw_move(self.items, left, place, 1)
                left += 1
        self.size = left
        return made

    @inner
    def owned_items(self) -> list[Unlent[T]]:
        made: list[Unlent[T]] = list()
        made.reserve(self.size)
        for item in self:
            made.append(raw_copy(item))
        raw_own(raw_spot(made))
        return made

    @inner
    def __delslice__(self: inout[Self], start: int | None, stop: int | None, step: int | None) -> None:
        by = slice_step(step)
        at = slice_start(start, by, self.size)
        count = slice_count(at, slice_stop(stop, by, self.size), by)
        if by < 0:
            at = at + (count - 1) * by
        size = abs(by)
        gone: list[T] = list()
        gone.reserve(count)
        for number in range(count):
            place = at + number * (size - 1)
            raw_send(gone.items, number, self.items, place, 1)
            gone.size += 1
            self.close(place, 1)
        if by != 1:
            gone.reverse()

    @inner
    @shares
    def __setslice__(self: inout[Self], other: list[T]) -> None: ...

    @inner
    def own___setslice__(
        self: inout[Self], start: int | None, stop: int | None, step: int | None, items: own[list[T]]
    ) -> None:
        by = slice_step(step)
        at = slice_start(start, by, self.size)
        end = slice_stop(stop, by, self.size)
        if by != 1:
            self.set_steps(at, by, slice_count(at, end, by), items)
            return
        count = max(end - at, 0)
        gone: list[T] = list()
        gone.reserve(count)
        raw_send(gone.items, 0, self.items, at, count)
        gone.size = count
        self.reserve(self.size - count + items.size)
        raw_move(self.items, at + items.size, at + count, self.size - at - count)
        raw_send(self.items, at, items.items, 0, items.size)
        self.size += items.size - count
        items.size = 0

    @inner
    def set_steps(self: inout[Self], start: int, by: int, count: int, items: inout[list[T]]) -> None:
        if items.size != count:
            raise ValueError(f"attempt to assign sequence of size {items.size} to extended slice of size {count}")
        for number in range(count):
            place = start + number * by
            before = raw_take(self.items, place)
            raw_send(self.items, place, items.items, number, 1)
            raw_put(items.items, number, before)
        items.reverse()

    @inner
    def equals_like[Q](self, other: list[Q]) -> bool:
        if self.size != other.size:
            return False
        for at in range(self.size):
            if raw_at(self.items, at) != raw_at(other.items, at):
                return False
        return True

    def __eq__(self, other: list[T]) -> bool:
        if self.size != other.size:
            return False
        for at in range(self.size):
            if not raw_same(raw_at(self.items, at), raw_at(other.items, at)):
                return False
        return True

    def __lt__(self, other: list[T]) -> bool:
        for at in range(min(self.size, other.size)):
            if not raw_same(raw_at(self.items, at), raw_at(other.items, at)):
                return raw_at(self.items, at) < raw_at(other.items, at)
        return self.size < other.size

    def __le__(self, other: list[T]) -> bool:
        for at in range(min(self.size, other.size)):
            if not raw_same(raw_at(self.items, at), raw_at(other.items, at)):
                return raw_at(self.items, at) <= raw_at(other.items, at)
        return self.size <= other.size

    @inner
    def __show__(self, out: inout[TextMaker]) -> None:
        out.add("[")
        for at in range(self.size):
            if at > 0:
                out.add(", ")
            raw_show(raw_at(self.items, at), out)
        out.add("]")

    def sort(self: inout[Self], reverse: bool = False) -> None:
        self.arrange(self.sorted_order(reverse))

    @inner
    def sorted_order(self, reverse: bool) -> list[int]:
        order: list[int] = list()
        order.reserve(self.size)
        for at in range(self.size):
            if raw_nan(self.items, at):
                raise ValueError("a sort key is nan, which has no order")
            raw_put(order.items, at, at)
        order.size = self.size
        if raw_ranked(self.items) == 0:
            self.order_run(order, 0, self.size, reverse)
        else:
            self.rank_run(order, (0, self.size), 0, reverse)
        return order

    @inner
    def rank_run(self, order: inout[list[int]], run: tuple[int, int], word: int, reverse: bool) -> None:
        first, last = run
        count = last - first
        kept: list[int] = list()
        kept.reserve(max(count, 1) * 2)
        ranks = kept.items
        for at in range(count):
            item = raw_at(order.items, first + at)
            raw_put(ranks, at * 2, raw_rank(self.items, item, word))
            raw_put(ranks, at * 2 + 1, item)
        how = raw_ranked(self.items)
        others: list[int] = list()
        others.reserve(count if how == 4 and word == 0 else 0)
        nexts = others.items
        is_joined = how == 4 and word == 0 and self.join_words(ranks, nexts, count)
        sort_ranks(ranks, count, reverse)
        for at in range(count):
            raw_put(order.items, first + at, raw_at(ranks, at * 2 + 1))
        may_tie = how == 1 or how == 4 or (how == 2 and word == 0)
        start = 0
        while may_tie and start < count:
            end = start + 1
            while end < count and raw_at(ranks, start * 2) == raw_at(ranks, end * 2):
                end += 1
            if end - start > 8 and word < 3:
                self.rank_run(order, (first + start, first + end), word + 1, reverse)
            elif end - start > 1 and not (is_joined and told_apart(ranks, nexts, (start, end), reverse)):
                self.order_run(order, first + start, first + end, reverse)
            elif end - start > 1:
                for at in range(start, end):
                    raw_put(order.items, first + at, raw_at(ranks, at * 2 + 1))
            start = end

    @inner
    def join_words(self, ranks: Raw[int], nexts: Raw[int], count: int) -> bool:
        low = high = raw_at(ranks, 0) if count > 0 else 0
        for at in range(1, count):
            low = min(low, raw_at(ranks, at * 2))
            high = max(high, raw_at(ranks, at * 2))
        if low < -(1 << 40) or high > 1 << 40 or high - low >= 1 << 24:
            return False
        bits = (high - low).bit_length()
        joined: Raw[int] = raw_new(count)
        for at in range(count):
            item = raw_at(ranks, at * 2 + 1)
            text = raw_rank(self.items, item, 1)
            if text >= 0 or text & 0x80808080808080 != 0:
                raw_free(joined)
                return False
            raw_put(joined, at, ((raw_at(ranks, at * 2) - low) << (63 - bits)) + (seven_bits(text) >> max(bits - 7, 0)))
            raw_put(nexts, item, text if bits > 7 else raw_rank(self.items, item, 2))
        for at in range(count):
            raw_put(ranks, at * 2, raw_at(joined, at))
        raw_free(joined)
        return True

    @inner
    def is_after(self, one: int, other: int, reverse: bool) -> bool:
        if reverse:
            return raw_at(self.items, one) < raw_at(self.items, other)
        return raw_at(self.items, other) < raw_at(self.items, one)

    @inner
    def order_run(self, order: inout[list[int]], first: int, last: int, reverse: bool) -> None:
        long = 8
        for start in range(first, last, long):
            for at in range(start + 1, min(start + long, last)):
                item = raw_at(order.items, at)
                to = at
                while to > start and self.is_after(raw_at(order.items, to - 1), item, reverse):
                    raw_put(order.items, to, raw_at(order.items, to - 1))
                    to -= 1
                raw_put(order.items, to, item)
        if long >= last - first:
            return
        spare: list[int] = list()
        spare.reserve(last - first)
        while long < last - first:
            spare.size = 0
            start = first
            while start < last:
                self.merge_order(order, spare, (start, min(start + long, last), min(start + long * 2, last)), reverse)
                start += long * 2
            raw_send(order.items, first, spare.items, 0, last - first)
            long *= 2

    @inner
    def merge_order(
        self, order: list[int], into: inout[list[int]], run: tuple[int, int, int], reverse: bool
    ) -> None:
        left, middle, end = run
        right = middle
        while left < middle or right < end:
            takes_right = left == middle
            if left < middle and right < end:
                takes_right = self.is_after(raw_at(order.items, left), raw_at(order.items, right), reverse)
            if takes_right:
                into.append(raw_at(order.items, right))
                right += 1
            else:
                into.append(raw_at(order.items, left))
                left += 1

    @inner
    def arrange(self: inout[Self], order: own[list[int]]) -> None:
        items: Raw[T] = raw_new(self.room)
        for at in range(self.size):
            raw_send(items, at, self.items, raw_at(order.items, at), 1)
        raw_free(self.items)
        self.items = items

    @inner
    def keep_at(self: inout[Self], order: own[list[int]]) -> None:
        stays = [False] * self.size
        items: Raw[T] = raw_new(max(order.size, 1))
        for at in range(order.size):
            stays[order[at]] = True
            raw_send(items, at, self.items, order[at], 1)
        before = self.items
        size = self.size
        self.items = items
        self.size = order.size
        self.room = max(order.size, 1)
        for at in range(size - 1, -1, -1):
            if not stays[at]:
                raw_drop(before, at)
        raw_free(before)

    @inner
    def keep_slice(self: inout[Self], start: int | None, stop: int | None, step: int | None) -> None:
        by = slice_step(step)
        at = slice_start(start, by, self.size)
        order: list[int] = []
        for _ in range(slice_count(at, slice_stop(stop, by, self.size), by)):
            order.append(at)
            at += by
        self.keep_at(order)

    @inner
    def best_at(self, largest: bool) -> int:
        best = 0
        for at in range(1, self.size):
            one = raw_at(self.items, best)
            other = raw_at(self.items, at)
            if one < other if largest else other < one:
                best = at
        return best if self.size > 0 else -1


def told_apart(ranks: Raw[int], nexts: Raw[int], run: tuple[int, int], reverse: bool) -> bool:
    first, last = run
    for start in range(first, last):
        item = raw_at(ranks, start * 2 + 1)
        next = raw_at(nexts, item)
        at = start
        while at > first and (raw_at(ranks, at * 2 - 2) < next if reverse else next < raw_at(ranks, at * 2 - 2)):
            raw_put(ranks, at * 2, raw_at(ranks, at * 2 - 2))
            raw_put(ranks, at * 2 + 1, raw_at(ranks, at * 2 - 1))
            at -= 1
        if at > first and raw_at(ranks, at * 2 - 2) == next:
            return False
        raw_put(ranks, at * 2, next)
        raw_put(ranks, at * 2 + 1, item)
    return True


def seven_bits(word: int) -> int:
    two = (word & 0x7F007F007F007F) | ((word & 0x7F007F007F007F00) >> 1)
    four = (two & 0x3FFF00003FFF) | ((two & 0x3FFF00003FFF0000) >> 2)
    return (four & 0xFFFFFFF) | ((four & 0xFFFFFFF00000000) >> 4)


def slice_step(step: int | None) -> int:
    if step is None:
        return 1
    if step == 0:
        raise ValueError("slice step cannot be zero")
    return max(step, -9223372036854775807)


def slice_start(start: int | None, step: int, size: int) -> int:
    if start is None:
        return 0 if step > 0 else size - 1
    return slice_place(start, step, size)


def slice_stop(stop: int | None, step: int, size: int) -> int:
    if stop is None:
        return size if step > 0 else -1
    return slice_place(stop, step, size)


def slice_place(at: int, step: int, size: int) -> int:
    if at < 0:
        place = at + size
        if place >= 0:
            return place
        return 0 if step > 0 else -1
    if at >= size:
        return size if step > 0 else size - 1
    return at


def slice_count(start: int, stop: int, step: int) -> int:
    if step == 1:
        return max(stop - start, 0)
    if step > 0:
        return (stop - start - 1) // step + 1 if start < stop else 0
    return (start - stop - 1) // -step + 1 if stop < start else 0


def range_turned(start: int, stop: int, step: int) -> list[int]:
    made: list[int] = list()
    count = range_length(start, stop, step)
    made.reserve(count)
    while count > 0:
        count -= 1
        made.append(range_at(start, count, step))
    return made


def turned_rows[T](rows: list[list[T]]) -> list[tuple[T, ...]]:
    made: list[tuple[T, ...]] = list()
    if rows.size == 0:
        return made
    count = raw_at(rows.items, 0).size
    for at in range(rows.size):
        count = min(count, raw_at(rows.items, at).size)
    for place in range(count):
        column: list[T] = list()
        column.reserve(rows.size)
        for at in range(rows.size):
            column.append(raw_at(raw_at(rows.items, at).items, place))
        made.append(tuple_of(column))
    return made


def check_rows[T](rows: list[list[T]]) -> None:
    for at in range(1, rows.size):
        size = raw_at(rows.items, at).size
        first = raw_at(rows.items, 0).size
        if size != first:
            some = "argument 1" if at == 1 else f"arguments 1-{at}"
            raise ValueError(f"zip() argument {at + 1} is {'shorter' if size < first else 'longer'} than {some}")


def fail_empty(at: int, name: str) -> None:
    if at < 0:
        raise ValueError(name + "() arg is an empty sequence")
