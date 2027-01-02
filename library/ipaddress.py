from collections.abc import Iterable, Iterator
from typing import Self

from _addresses import (
    WORD,
    AddressValueError,
    Block,
    NetmaskValueError,
    Words,
    address_given,
    address_pointer,
    address_text,
    as_v4,
    bare_text,
    blocks_between,
    carrier,
    cleared,
    collapsed,
    crossed,
    exploded_v6,
    formatted,
    host_range,
    interface_given,
    ip_version,
    is_mapped,
    link_local,
    long_text,
    loopback,
    low_ones,
    moved,
    multicast,
    net_mask,
    network_given,
    packed_words,
    plus,
    pointer_v4,
    pointer_v6,
    private,
    private_block,
    reduced,
    reserved,
    site_local,
    starts,
    united,
    unspecified,
    v6_words,
)

IPV4LENGTH = 32
IPV6LENGTH = 128


class Spanning[N]:
    @inner
    def _spanned(self) -> Block:
        raise NotImplementedError

    @inner
    def _width(self) -> int:
        raise NotImplementedError

    @inner
    def _spanning(self, block: Block) -> N:
        raise NotImplementedError


class BaseAddress[N](Spanning[N]):
    def __init__(self, words: Words, bits: int, prefix: int, scope: str | None) -> None:
        self._words: Words = words
        self._bits: int = bits
        self._prefix: int = prefix
        self._scope: str | None = scope

    @inner
    def _width(self) -> int:
        return self._bits

    def __str__(self) -> str:
        return address_text(self._words, self._bits, self._scope)

    def __int__(self) -> int:
        if self._words[0] != 0 or self._words[1] != 0 or self._words[2] >> 31 != 0:
            raise OverflowError("this IPv6 address does not fit in the 64 bits of an int; read its bytes as `packed`")
        return (self._words[2] << 32) | self._words[3]

    @inner
    def _order(self) -> tuple[Words, int, Words]:
        return cleared(self._words, self._bits - self._prefix), self._prefix, self._words

    def __eq__(self, other: Self) -> bool:
        return (
            self._words == other._words
            and self._prefix == other._prefix
            and self._scope == other._scope
        )

    def __lt__(self, other: Self) -> bool:
        return self._order() < other._order()

    def __le__(self, other: Self) -> bool:
        return self._order() < other._order() or (
            self._order() == other._order() and self._scope == other._scope
        )

    def __gt__(self, other: Self) -> bool:
        return self._order() > other._order() or (
            self._order() == other._order() and self._scope != other._scope
        )

    def __ge__(self, other: Self) -> bool:
        return self._order() >= other._order()

    @property
    def version(self) -> int:
        return ip_version(self._bits)

    @property
    def max_prefixlen(self) -> int:
        return self._bits

    @property
    def compressed(self) -> str:
        return str(self)

    @property
    def packed(self) -> bytes:
        return self._words[3].to_bytes(4, "big") if self._bits == 32 else packed_words(self._words)

    @property
    def is_multicast(self) -> bool:
        return multicast(self._words, self._bits)

    @property
    def is_reserved(self) -> bool:
        return reserved(self._words, self._bits)

    @property
    def is_link_local(self) -> bool:
        return link_local(self._words, self._bits)

    @property
    def is_private(self) -> bool:
        return private(self._words, self._bits)

    @property
    def is_global(self) -> bool:
        if as_v4(self._words, self._bits) and carrier(self._words):
            return False
        return not private(self._words, self._bits)

    @property
    def is_unspecified(self) -> bool:
        return unspecified(self._words, self._bits)

    @property
    def is_loopback(self) -> bool:
        return loopback(self._words, self._bits)


class BaseV4(BaseAddress[IPv4Network]):
    @property
    def exploded(self) -> str:
        return str(self)

    @property
    def reverse_pointer(self) -> str:
        return pointer_v4(str(self))

    @property
    def ipv6_mapped(self) -> IPv6Address:
        return IPv6Address(0, _words=(0, 0, 65535, self._words[3]))


class BaseV6(BaseAddress[IPv6Network]):
    @property
    def exploded(self) -> str:
        return exploded_v6(self._words, self._scope, "")

    @property
    def reverse_pointer(self) -> str:
        return address_pointer(self._words, self.exploded)

    @property
    def scope_id(self) -> str | None:
        return self._scope

    @property
    def is_site_local(self) -> bool:
        return site_local(self._words)

    @property
    def ipv4_mapped(self) -> IPv4Address | None:
        return IPv4Address(self._words[3]) if is_mapped(self._words, 128) else None

    @property
    def teredo(self) -> tuple[IPv4Address, IPv4Address] | None:
        if self._words[0] != 0x20010000:
            return None
        return IPv4Address(self._words[1]), IPv4Address(self._words[3] ^ WORD)

    @property
    def sixtofour(self) -> IPv4Address | None:
        if self._words[0] >> 16 != 0x2002:
            return None
        return IPv4Address(((self._words[0] & 65535) << 16) | (self._words[1] >> 16))


@handle
class IPv4Address(BaseV4):
    def __init__(self, address: int | str | bytes, *, _words: Words | None = None) -> None:
        found, _ = address_given(address, 32, _words, None)
        super().__init__(found, 32, 32, None)

    @inner
    def _spanned(self) -> Block:
        return self._words, 32

    @inner
    def _spanning(self, block: Block) -> IPv4Network:
        return IPv4Network(0, _made=(*block, None))

    def __repr__(self) -> str:
        return f"IPv4Address({str(self)!r})"

    def __format__(self, spec: str) -> str:
        return formatted(self._words, 32, str(self), spec, "IPv4Address")

    def __add__(self, other: int) -> IPv4Address:
        return IPv4Address(0, _words=moved(self._words, other, 32))

    def __sub__(self, other: int) -> IPv4Address:
        return IPv4Address(0, _words=moved(self._words, -other, 32))

    def __hash__(self) -> int:
        return self._words[3]


@handle
class IPv6Address(BaseV6):
    def __init__(
        self, address: int | str | bytes, *, _words: Words | None = None, _scope: str | None = None
    ) -> None:
        found, zone = address_given(address, 128, _words, _scope)
        super().__init__(found, 128, 128, zone)

    @inner
    def _spanned(self) -> Block:
        return self._words, 128

    @inner
    def _spanning(self, block: Block) -> IPv6Network:
        return IPv6Network(0, _made=(*block, None))

    def __repr__(self) -> str:
        return f"IPv6Address({str(self)!r})"

    def __format__(self, spec: str) -> str:
        return formatted(self._words, 128, str(self), spec, "IPv6Address")

    def __add__(self, other: int) -> IPv6Address:
        return IPv6Address(0, _words=moved(self._words, other, 128))

    def __sub__(self, other: int) -> IPv6Address:
        return IPv6Address(0, _words=moved(self._words, -other, 128))

    def __hash__(self) -> int:
        return hash((reduced(self._words), self._scope))


@handle
class IPv4Interface(BaseV4):
    def __init__(
        self, address: int | str | bytes | tuple[int | str | bytes, int | str], *, _words: Words | None = None
    ) -> None:
        found, prefix, _ = interface_given(address, 32, _words)
        super().__init__(found, 32, prefix, None)

    def __str__(self) -> str:
        return self.with_prefixlen

    def __repr__(self) -> str:
        return f"IPv4Interface({str(self)!r})"

    def __format__(self, spec: str) -> str:
        return formatted(self._words, 32, str(self), spec, "IPv4Interface")

    def __add__(self, other: int) -> IPv4Interface:
        return IPv4Interface(0, _words=moved(self._words, other, 32))

    def __sub__(self, other: int) -> IPv4Interface:
        return IPv4Interface(0, _words=moved(self._words, -other, 32))

    def __hash__(self) -> int:
        return hash((self._words[3], self._prefix, cleared(self._words, 32 - self._prefix)[3]))

    @property
    def ip(self) -> IPv4Address:
        return IPv4Address(0, _words=self._words)

    @property
    def network(self) -> IPv4Network:
        return IPv4Network(0, _made=(cleared(self._words, 32 - self._prefix), self._prefix, None))

    @property
    def netmask(self) -> IPv4Address:
        return IPv4Address(0, _words=net_mask(32, self._prefix))

    @property
    def hostmask(self) -> IPv4Address:
        return IPv4Address(0, _words=low_ones(32 - self._prefix))

    @property
    def with_prefixlen(self) -> str:
        return f"{bare_text(self._words, 32)}/{self._prefix}"

    @property
    def with_netmask(self) -> str:
        return f"{bare_text(self._words, 32)}/{self.netmask}"

    @property
    def with_hostmask(self) -> str:
        return f"{bare_text(self._words, 32)}/{self.hostmask}"

    @property
    def is_unspecified(self) -> bool:
        return False


@handle
class IPv6Interface(BaseV6):
    def __init__(
        self, address: int | str | bytes | tuple[int | str | bytes, int | str], *, _words: Words | None = None
    ) -> None:
        found, prefix, zone = interface_given(address, 128, _words)
        super().__init__(found, 128, prefix, zone)

    def __str__(self) -> str:
        return f"{address_text(self._words, 128, self._scope)}/{self._prefix}"

    def __repr__(self) -> str:
        return f"IPv6Interface({str(self)!r})"

    def __format__(self, spec: str) -> str:
        return formatted(self._words, 128, str(self), spec, "IPv6Interface")

    def __add__(self, other: int) -> IPv6Interface:
        return IPv6Interface(0, _words=moved(self._words, other, 128))

    def __sub__(self, other: int) -> IPv6Interface:
        return IPv6Interface(0, _words=moved(self._words, -other, 128))

    def __hash__(self) -> int:
        return hash(
            (reduced(self._words), self._prefix, reduced(cleared(self._words, 128 - self._prefix)))
        )

    @property
    def ip(self) -> IPv6Address:
        return IPv6Address(0, _words=self._words)

    @property
    def network(self) -> IPv6Network:
        first = cleared(self._words, 128 - self._prefix)
        return IPv6Network(
            0, _made=(first, self._prefix, self._scope if first == self._words else None)
        )

    @property
    def netmask(self) -> IPv6Address:
        return IPv6Address(0, _words=net_mask(128, self._prefix))

    @property
    def hostmask(self) -> IPv6Address:
        return IPv6Address(0, _words=low_ones(128 - self._prefix))

    @property
    def exploded(self) -> str:
        return exploded_v6(self._words, self._scope, f"/{self._prefix}")

    @property
    def with_prefixlen(self) -> str:
        return f"{bare_text(self._words, 128)}/{self._prefix}"

    @property
    def with_netmask(self) -> str:
        return f"{bare_text(self._words, 128)}/{self.netmask}"

    @property
    def with_hostmask(self) -> str:
        return f"{bare_text(self._words, 128)}/{self.hostmask}"

    @property
    def is_unspecified(self) -> bool:
        return self._words == (0, 0, 0, 0) and self.network.is_unspecified

    @property
    def is_loopback(self) -> bool:
        return loopback(self._words, 128) and self.network.is_loopback


def address_side(other: IPv4Address | IPv6Address | IPv4Interface | IPv6Interface) -> tuple[Words, int]:
    if isinstance(other, IPv4Address):
        return other._words, 32
    if isinstance(other, IPv4Interface):
        return other._words, 32
    if isinstance(other, IPv6Address):
        return other._words, 128
    return other._words, 128


def network_side(other: IPv4Network | IPv6Network) -> tuple[Words, int, int]:
    if isinstance(other, IPv4Network):
        return other._first, other._prefix, 32
    return other._first, other._prefix, 128


class BaseNetwork[N](Spanning[N]):
    def __init__(self, first: Words, bits: int, prefix: int, scope: str | None) -> None:
        self._first: Words = first
        self._bits: int = bits
        self._prefix: int = prefix
        self._scope: str | None = scope

    @inner
    def _width(self) -> int:
        return self._bits

    @inner
    def _last(self) -> Words:
        return united(self._first, low_ones(self._bits - self._prefix))

    @inner
    def _same_start(self, other: Self) -> bool:
        return self._first == other._first and self._scope == other._scope

    @inner
    def _start_text(self) -> str:
        return address_text(self._first, self._bits, self._scope)

    def __str__(self) -> str:
        return f"{self._start_text()}/{self._prefix}"

    def __eq__(self, other: Self) -> bool:
        return (
            self._first == other._first
            and self._prefix == other._prefix
            and self._scope == other._scope
        )

    def __lt__(self, other: Self) -> bool:
        return (
            self._prefix < other._prefix if self._same_start(other) else self._first < other._first
        )

    def __le__(self, other: Self) -> bool:
        return (
            self._prefix <= other._prefix if self._same_start(other) else self._first < other._first
        )

    def __gt__(self, other: Self) -> bool:
        return (
            self._prefix > other._prefix if self._same_start(other) else self._first >= other._first
        )

    def __ge__(self, other: Self) -> bool:
        return (
            self._prefix >= other._prefix
            if self._same_start(other)
            else self._first >= other._first
        )

    def __contains__(self, other: IPv4Address | IPv6Address | IPv4Interface | IPv6Interface) -> bool:
        words, bits = address_side(other)
        return bits == self._bits and cleared(words, bits - self._prefix) == self._first

    @property
    def version(self) -> int:
        return ip_version(self._bits)

    @property
    def max_prefixlen(self) -> int:
        return self._bits

    @property
    def prefixlen(self) -> int:
        return self._prefix

    @property
    def num_addresses(self) -> int:
        if self._bits - self._prefix > 62:
            raise OverflowError(f"the number of addresses in {self!s} does not fit in the 64 bits of an int")
        return 1 << (self._bits - self._prefix)

    @property
    def compressed(self) -> str:
        return str(self)

    @property
    def exploded(self) -> str:
        if self._bits == 32:
            return str(self)
        return f"{long_text(v6_words(self._start_text()))}/{self._prefix}"

    @property
    def reverse_pointer(self) -> str:
        return pointer_v4(str(self)) if self._bits == 32 else pointer_v6(self.exploded)

    @property
    def with_prefixlen(self) -> str:
        return str(self)

    @property
    def with_netmask(self) -> str:
        return (
            f"{self._start_text()}/{address_text(net_mask(self._bits, self._prefix), self._bits, None)}"
        )

    @property
    def with_hostmask(self) -> str:
        mask = address_text(low_ones(self._bits - self._prefix), self._bits, None)
        return f"{self._start_text()}/{mask}"

    @property
    def is_multicast(self) -> bool:
        return multicast(self._first, self._bits) and multicast(self._last(), self._bits)

    @property
    def is_reserved(self) -> bool:
        return reserved(self._first, self._bits) and reserved(self._last(), self._bits)

    @property
    def is_link_local(self) -> bool:
        return link_local(self._first, self._bits) and link_local(self._last(), self._bits)

    @property
    def is_private(self) -> bool:
        return private_block(self._first, self._last(), self._bits)

    @property
    def is_global(self) -> bool:
        if self._bits == 32 and carrier(self._first) and carrier(self._last()):
            return False
        return not private_block(self._first, self._last(), self._bits)

    @property
    def is_unspecified(self) -> bool:
        return unspecified(self._first, self._bits) and unspecified(self._last(), self._bits)

    @property
    def is_loopback(self) -> bool:
        return loopback(self._first, self._bits) and loopback(self._last(), self._bits)

    @inner
    def _nth(self, n: int) -> Words:
        first, last = self._first, self._last()
        over, words = plus(first, n) if n >= 0 else plus(last, n + 1)
        if over != 0 or words > last or words < first:
            raise IndexError("address out of range")
        return words

    def overlaps(self, other: IPv4Network | IPv6Network) -> bool:
        first, prefix, bits = network_side(other)
        free = self._bits - min(self._prefix, prefix)
        return bits == self._bits and cleared(self._first, free) == cleared(first, free)

    def subnet_of(self, other: IPv4Network | IPv6Network) -> bool:
        first, prefix, bits = network_side(other)
        if bits != self._bits:
            raise TypeError(f"{self!s} and {other} are not of the same version")
        return prefix <= self._prefix and cleared(self._first, bits - prefix) == first

    def supernet_of(self, other: IPv4Network | IPv6Network) -> bool:
        first, prefix, bits = network_side(other)
        if bits != self._bits:
            raise TypeError(f"{other} and {self!s} are not of the same version")
        return self._prefix <= prefix and cleared(first, bits - self._prefix) == self._first

    def compare_networks(self, other: IPv4Network | IPv6Network) -> int:
        first, prefix, bits = network_side(other)
        if bits != self._bits:
            raise TypeError(f"{self!s} and {other} are not of the same type")
        if self._first == first and self._prefix == prefix:
            return 0
        return -1 if (self._first, self._prefix) < (first, prefix) else 1

    @inner
    def _longer(self, prefixlen_diff: int, new_prefix: int | None) -> int:
        if self._prefix == self._bits:
            return self._bits
        more = prefixlen_diff
        if new_prefix is not None:
            if new_prefix < self._prefix:
                raise ValueError("new prefix must be longer")
            if prefixlen_diff != 1:
                raise ValueError("cannot set prefixlen_diff and new_prefix")
            more = new_prefix - self._prefix
        if more < 0:
            raise ValueError("prefix length diff must be > 0")
        if self._prefix + more > self._bits:
            raise ValueError(f"prefix length diff {self._prefix + more} is invalid for netblock {self!s}")
        return self._prefix + more

    @inner
    def _shorter(self, prefixlen_diff: int, new_prefix: int | None) -> int:
        if self._prefix == 0:
            return 0
        less = prefixlen_diff
        if new_prefix is not None:
            if new_prefix > self._prefix:
                raise ValueError("new prefix must be shorter")
            if prefixlen_diff != 1:
                raise ValueError("cannot set prefixlen_diff and new_prefix")
            less = self._prefix - new_prefix
        if less > self._prefix:
            raise ValueError(f"current prefixlen is {self._prefix}, cannot have a prefixlen_diff of {less}")
        if less < 0:
            raise ValueError("negative shift count")
        return self._prefix - less

    @inner
    def _left_without(self, other: IPv4Network | IPv6Network) -> list[Block]:
        first, prefix, bits = network_side(other)
        if bits != self._bits:
            raise TypeError(f"{self!s} and {other} are not of the same version")
        if prefix < self._prefix or cleared(first, bits - self._prefix) != self._first:
            raise ValueError(f"{other} not contained in {self!s}")
        out: list[Block] = []
        for length in range(self._prefix + 1, prefix + 1):
            free = bits - length
            out.append((crossed(cleared(first, free), crossed(low_ones(free + 1), low_ones(free))), length))
        return out


@handle
class IPv4Network(BaseNetwork[IPv4Network]):
    def __init__(
        self,
        address: int | str | bytes | tuple[int | str | bytes, int | str],
        strict: bool = True,
        *,
        _made: tuple[Words, int, str | None] | None = None,
    ) -> None:
        first, prefix, _ = network_given(address, strict, 32, _made)
        super().__init__(first, 32, prefix, None)

    @inner
    def _spanned(self) -> Block:
        return self._first, self._prefix

    @inner
    def _spanning(self, block: Block) -> IPv4Network:
        return IPv4Network(0, _made=(*block, None))

    def __repr__(self) -> str:
        return f"IPv4Network({str(self)!r})"

    def __hash__(self) -> int:
        return hash((self._first[3], net_mask(32, self._prefix)[3]))

    def __getitem__(self, n: int) -> IPv4Address:
        return IPv4Address(0, _words=self._nth(n))

    def __iter__(self) -> Iterator[IPv4Address]:
        for words in starts(self._first, self._last(), 0):
            yield IPv4Address(0, _words=words)

    @property
    def network_address(self) -> IPv4Address:
        return IPv4Address(0, _words=self._first)

    @property
    def broadcast_address(self) -> IPv4Address:
        return IPv4Address(0, _words=self._last())

    @property
    def netmask(self) -> IPv4Address:
        return IPv4Address(0, _words=net_mask(32, self._prefix))

    @property
    def hostmask(self) -> IPv4Address:
        return IPv4Address(0, _words=low_ones(32 - self._prefix))

    def hosts(self) -> Iterator[IPv4Address]:
        first, last = host_range(self._first, self._last(), 32)
        for words in starts(first, last, 0):
            yield IPv4Address(0, _words=words)

    def subnets(self, prefixlen_diff: int = 1, new_prefix: int | None = None) -> Iterator[IPv4Network]:
        prefix = self._longer(prefixlen_diff, new_prefix)
        for first in starts(self._first, self._last(), 32 - prefix):
            yield IPv4Network(0, _made=(first, prefix, None))

    def supernet(self, prefixlen_diff: int = 1, new_prefix: int | None = None) -> IPv4Network:
        prefix = self._shorter(prefixlen_diff, new_prefix)
        return IPv4Network(0, _made=(cleared(self._first, 32 - prefix), prefix, None))

    def address_exclude(self, other: IPv4Network | IPv6Network) -> Iterator[IPv4Network]:
        for first, prefix in self._left_without(other):
            yield IPv4Network(0, _made=(first, prefix, None))


@handle
class IPv6Network(BaseNetwork[IPv6Network]):
    def __init__(
        self,
        address: int | str | bytes | tuple[int | str | bytes, int | str],
        strict: bool = True,
        *,
        _made: tuple[Words, int, str | None] | None = None,
    ) -> None:
        first, prefix, zone = network_given(address, strict, 128, _made)
        super().__init__(first, 128, prefix, zone)

    @inner
    def _spanned(self) -> Block:
        return self._first, self._prefix

    @inner
    def _spanning(self, block: Block) -> IPv6Network:
        return IPv6Network(0, _made=(*block, None))

    def __repr__(self) -> str:
        return f"IPv6Network({str(self)!r})"

    def __hash__(self) -> int:
        return hash((reduced(self._first), reduced(net_mask(128, self._prefix))))

    def __getitem__(self, n: int) -> IPv6Address:
        return IPv6Address(0, _words=self._nth(n))

    def __iter__(self) -> Iterator[IPv6Address]:
        for words in starts(self._first, self._last(), 0):
            yield IPv6Address(0, _words=words)

    @property
    def network_address(self) -> IPv6Address:
        return IPv6Address(0, _words=self._first, _scope=self._scope)

    @property
    def broadcast_address(self) -> IPv6Address:
        return IPv6Address(0, _words=self._last())

    @property
    def netmask(self) -> IPv6Address:
        return IPv6Address(0, _words=net_mask(128, self._prefix))

    @property
    def hostmask(self) -> IPv6Address:
        return IPv6Address(0, _words=low_ones(128 - self._prefix))

    @property
    def is_site_local(self) -> bool:
        return site_local(self._first) and site_local(self._last())

    def hosts(self) -> Iterator[IPv6Address]:
        first, last = host_range(self._first, self._last(), 128)
        zone = self._scope if self._prefix == 128 else None
        for words in starts(first, last, 0):
            yield IPv6Address(0, _words=words, _scope=zone)

    def subnets(self, prefixlen_diff: int = 1, new_prefix: int | None = None) -> Iterator[IPv6Network]:
        prefix = self._longer(prefixlen_diff, new_prefix)
        zone = self._scope if self._prefix == 128 else None
        for first in starts(self._first, self._last(), 128 - prefix):
            yield IPv6Network(0, _made=(first, prefix, zone))

    def supernet(self, prefixlen_diff: int = 1, new_prefix: int | None = None) -> IPv6Network:
        prefix = self._shorter(prefixlen_diff, new_prefix)
        zone = self._scope if self._prefix == 0 else None
        return IPv6Network(0, _made=(cleared(self._first, 128 - prefix), prefix, zone))

    def address_exclude(self, other: IPv4Network | IPv6Network) -> Iterator[IPv6Network]:
        for first, prefix in self._left_without(other):
            yield IPv6Network(0, _made=(first, prefix, None))


def ip_address(address: int | str | bytes) -> IPv4Address | IPv6Address:
    try:
        return IPv4Address(address)
    except AddressValueError:
        pass
    try:
        return IPv6Address(address)
    except AddressValueError:
        pass
    raise ValueError(f"{address!r} does not appear to be an IPv4 or IPv6 address")


def ip_network(
    address: int | str | bytes | tuple[int | str | bytes, int | str], strict: bool = True
) -> IPv4Network | IPv6Network:
    try:
        return IPv4Network(address, strict)
    except (AddressValueError, NetmaskValueError):
        pass
    try:
        return IPv6Network(address, strict)
    except (AddressValueError, NetmaskValueError):
        pass
    raise ValueError(f"{address!r} does not appear to be an IPv4 or IPv6 network")


def ip_interface(
    address: int | str | bytes | tuple[int | str | bytes, int | str],
) -> IPv4Interface | IPv6Interface:
    try:
        return IPv4Interface(address)
    except (AddressValueError, NetmaskValueError):
        pass
    try:
        return IPv6Interface(address)
    except (AddressValueError, NetmaskValueError):
        pass
    raise ValueError(f"{address!r} does not appear to be an IPv4 or IPv6 interface")


def v4_int_to_packed(address: int) -> bytes:
    if address < 0 or address > WORD:
        raise ValueError("Address negative or too large for IPv4")
    return address.to_bytes(4, "big")


def v6_int_to_packed(address: int) -> bytes:
    if address < 0:
        raise ValueError("Address negative or too large for IPv6")
    return address.to_bytes(16, "big")


def summarize_address_range[N](first: Spanning[N], last: Spanning[N]) -> Iterator[N]:
    (start, bits), (end, _) = first._spanned(), last._spanned()
    if start > end:
        raise ValueError("last IP address must be greater than first")
    for block in blocks_between(start, end, bits):
        yield first._spanning(block)


def collapse_addresses[N, A: Spanning[N]](addresses: Iterable[A]) -> Iterator[N]:
    given = list(addresses)
    if not given:
        return
    blocks = [address._spanned() for address in given]
    for block in collapsed(blocks, given[0]._width()):
        yield given[0]._spanning(block)


__all__ = [
    "IPV4LENGTH",
    "IPV6LENGTH",
    "AddressValueError",
    "IPv4Address",
    "IPv4Interface",
    "IPv4Network",
    "IPv6Address",
    "IPv6Interface",
    "IPv6Network",
    "NetmaskValueError",
    "collapse_addresses",
    "ip_address",
    "ip_interface",
    "ip_network",
    "summarize_address_range",
    "v4_int_to_packed",
    "v6_int_to_packed",
]
