from __future__ import annotations

import copy
import os
from collections.abc import Callable, Iterator
from typing import Final, Self

from typethon import borrow, inout, own
from typethon.libraries.io.definitions import BinaryIO, BytesIO
from typethon.libraries.tarfile.parts.definitions import (
    AREGTYPE,
    BLKTYPE,
    BLOCKSIZE,
    CHRTYPE,
    CONTTYPE,
    DEFAULT_FORMAT,
    DIRTYPE,
    ENCODING,
    FIFOTYPE,
    GNU_FORMAT,
    GNUTYPE_LONGLINK,
    GNUTYPE_LONGNAME,
    GNUTYPE_SPARSE,
    LNKTYPE,
    PAX_FORMAT,
    PYTHON,
    RECORDSIZE,
    REGTYPE,
    SYMTYPE,
    USTAR_FORMAT,
    XGLTYPE,
    XHDTYPE,
    AbsoluteLinkError,
    AbsolutePathError,
    CompressionError,
    ExtractError,
    FilterError,
    HeaderError,
    LinkFallbackError,
    LinkOutsideDestinationError,
    OutsideDestinationError,
    ReadError,
    SpecialFileError,
    StreamError,
    TarError,
    TarInfo,
    absolute,
    filled,
    gzip_label,
    header_bytes,
    holds_tar,
    listed,
    member_at,
    normal,
    recognized,
    split_mode,
    type_of,
    unpacked,
    zipped_bytes,
)

NAMES_FILE: Final = 0


class Plan:
    def __init__(self, info: TarInfo) -> None:
        self.name: str = info.name
        self.linkname: str = info.linkname
        self.type: bytes = info.type
        self.mode: int | None = info.mode
        self.mtime: float = float(info.mtime)
        self.owned: bool = True
        self.uid: int = info.uid
        self.gid: int = info.gid
        self.uname: str = info.uname
        self.gname: str = info.gname
        self.offset: int = info.offset
        self.start: int = info.offset_data
        self.size: int = info.size


def reachable(path: str) -> None:
    try:
        ttw__native_fs_stat(path, False)
    except FileNotFoundError:
        return


def entered(base: str, name: str, links: inout[dict[str, str]]) -> str:
    here = os.path.join(base, name)
    kind = ttw__native_fs_kind(here, False)
    if kind == 0:
        reachable(here)
    if kind != 3:
        return here
    if here not in links:
        links[here] = ""
        reached = walked(base, ttw__native_fs_readlink(here), links)
        links[here] = reached
    if links[here] == "":
        ttw__native_fs_stat(here, True)
    return links[here]


def walked(base: str, rest: str, links: inout[dict[str, str]]) -> str:
    at = "/" if rest.startswith("/") else base
    for name in rest.split("/"):
        if NAMES_FILE == 1 and ttw__native_fs_kind(at, False) not in (0, 2):
            os.listdir(at)
        if name == "..":
            at = os.path.dirname(at)
        elif name != "" and name != ".":
            at = entered(at, name, links)
    return at


def real(path: str) -> str:
    links: dict[str, str] = {}
    return walked(ttw__native_fs_getcwd(), path, links)


def inside(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder if folder.endswith("/") else f"{folder}/")


def limited_mode(member: TarInfo, for_data: bool) -> int | None:
    mode = member.mode & 0o755
    if not for_data:
        return mode
    if member.isreg() or member.islnk():
        if mode & 0o100 == 0:
            mode &= ~0o111
        return mode | 0o600
    if member.isdir() or member.issym():
        return None
    raise SpecialFileError(f"{member.name!r} is a special file")


def outside(name: str, target: str) -> str:
    return f"{name!r} would be extracted to {target!r}, which is outside the destination"


def link_inside(member: TarInfo, name: str, folder: str, target: str) -> str:
    if member.linkname.startswith("/"):
        raise AbsoluteLinkError(f"{member.name!r} is a link to an absolute path")
    if target == folder:
        raise OutsideDestinationError(outside(member.name, target))
    linkname = normal(member.linkname)
    base = os.path.join(folder, os.path.dirname(name.rstrip("/"))) if member.issym() else folder
    reached = real(os.path.join(base, linkname))
    if not inside(reached, folder):
        raise LinkOutsideDestinationError(
            f"{member.name!r} would link to {reached!r}, which is outside the destination"
        )
    return linkname


def planned(member: TarInfo, path: str, trust: str) -> Plan:
    plan = Plan(member)
    if trust == "fully_trusted":
        return plan
    folder = real(path)
    name = member.name.lstrip("/")
    if ".." in name.split("/"):
        name = normal(name)
    target = real(os.path.join(folder, name))
    if not inside(target, folder):
        raise OutsideDestinationError(outside(member.name, target))
    plan.name = name
    plan.mode = limited_mode(member, trust == "data")
    if trust == "data":
        plan.owned = False
        if member.issym() or member.islnk():
            plan.linkname = link_inside(member, name, folder, target)
    return plan


def fallback(plan: Plan, found: TarInfo, path: str, trust: str) -> Plan:
    try:
        renamed = copy.deepcopy(found)
        renamed.name = plan.name
        planned(renamed, path, trust)
        return planned(found, path, trust)
    except (FilterError, OSError) as e:
        raise LinkFallbackError(
            f"link {plan.name!r} would be extracted as a copy of {found.name!r}, which was rejected"
        ) from e


def trusted_as(name: str | None) -> str:
    if name is None:
        return "data" if PYTHON >= 314 else "fully_trusted"
    if name not in ("data", "tar", "fully_trusted"):
        raise ValueError(f"filter {name!r} not found")
    return name


def make_folder(target: str, mode: int | None) -> None:
    try:
        os.mkdir(target, 0o777 if mode is None else 0o700)
    except FileExistsError:
        if not os.path.isdir(target):
            raise


def linked(plan: Plan, target: str, root: str) -> bool:
    if plan.type == SYMTYPE:
        if os.path.lexists(target):
            os.unlink(target)
        os.symlink(plan.linkname, target)
        return True
    held = os.path.join(root, plan.linkname)
    if not os.path.exists(held):
        return False
    if PYTHON >= 313 and os.path.lexists(target):
        os.unlink(target)
    os.link(real(held), target)
    return True


def give(plan: Plan, target: str, numeric: bool) -> None:
    uid = -1 if numeric or plan.uname == "" else ttw__native_fs_account_id(plan.uname, False)
    gid = -1 if numeric or plan.gname == "" else ttw__native_fs_account_id(plan.gname, True)
    try:
        ttw__native_fs_chown(target, plan.uid if uid < 0 else uid, plan.gid if gid < 0 else gid)
    except OSError as e:
        raise ExtractError("could not change owner") from e
    except OverflowError as e:
        if PYTHON < 313:
            raise
        raise ExtractError("could not change owner") from e


def set_mode(plan: Plan, target: str) -> None:
    mode = plan.mode
    if mode is not None:
        os.chmod(target, mode)


def set_attributes(plan: Plan, target: str, numeric: bool, folder: bool) -> None:
    if plan.type == SYMTYPE:
        return
    if plan.owned and os.geteuid() == 0:
        give(plan, target, numeric)
    try:
        if not folder:
            set_mode(plan, target)
        os.utime(target, (plan.mtime, plan.mtime))
        if folder:
            set_mode(plan, target)
    except OSError as e:
        raise ExtractError("could not change mode or modification time") from e


def finish_folder(member: TarInfo, path: str, trust: str, numeric: bool) -> None:
    try:
        plan = planned(member, path, trust)
    except (FilterError, OSError):
        return
    target = os.path.join(path, plan.name)
    if ttw__native_fs_kind(target, False) != 2:
        return
    try:
        set_attributes(plan, target, numeric, True)
    except ExtractError:
        return


def kept_by(info: own[TarInfo], choose: Callable[[own[TarInfo]], TarInfo | None] | None) -> TarInfo | None:
    if choose is None:
        return info
    return choose(info)


def link_name(name: str, linkname: str, symbolic: bool) -> str:
    folder = os.path.dirname(name) if symbolic else ""
    return f"{folder}/{linkname}" if folder != "" and linkname != "" else folder + linkname


def in_memory(data: bytes) -> BinaryIO:
    return BytesIO(data)


def print_members(members: list[TarInfo], verbose: bool) -> None:
    for member in members:
        print(listed(member, verbose))


class TarFile:
    def __init__(self, name: str | None = None, mode: str = "r") -> None:
        if mode not in ("r", "a", "w", "x"):
            raise ValueError("mode must be 'r', 'a', 'w' or 'x'")
        if mode == "a":
            raise NotImplementedError("typethon does not append to an archive; write a new one with mode 'w'")
        self.name: str | None = None if name is None else absolute(name)
        self.mode: str = mode
        self.closed: bool = False
        self.pax_headers: dict[str, str] = {}
        self.members: list[TarInfo] = []
        self.data: bytes = b""
        self.tail: list[bytes] = []
        self.offset: int = 0
        self.gzipped: bool = False
        self.level: int = 9
        self.label: bytes = b""
        self.onto: str = ""
        self.inodes: dict[tuple[int, int], str] = {}
        self.unames: dict[int, str] = {}
        self.gnames: dict[int, str] = {}
        if name is not None and mode == "r":
            self.load(ttw__native_fs_read_bytes(name), "tar")
        elif name is not None:
            self.create(name)

    def load(self: inout[Self], data: bytes, packing: str) -> None:
        if packing == "gz":
            self.data = unpacked(data)
        elif packing == "tar":
            self.data = data
        else:
            self.data = recognized(data)
        at = 0
        while True:
            info = member_at(self.data, at, self.pax_headers)
            if info is None:
                return
            at = info.after
            self.members.append(info)

    def create(self: inout[Self], path: str) -> None:
        if self.mode == "x":
            ttw__native_fs_touch(path, False, 0o666)
        else:
            ttw__native_fs_write_bytes(path, b"")
        self.onto = absolute(path)

    def __enter__(self) -> Self:
        self.check("rwx")
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        if exc_type is None:
            self.close()
        else:
            self.finish(False)

    def __iter__(self) -> Iterator[TarInfo]:
        for member in self.members:
            yield member

    def check(self, modes: str) -> None:
        if self.closed:
            raise OSError("TarFile is closed")
        if self.mode not in modes:
            raise OSError(f"bad operation for mode {self.mode!r}")

    def keep(self: inout[Self], chunk: bytes) -> None:
        self.tail.append(chunk)
        self.offset += len(chunk)

    def whole(self) -> bytes:
        body = b"".join(self.tail)
        return zipped_bytes(body, self.level, self.label) if self.gzipped else body

    def finish(self: inout[Self], ended: bool) -> None:
        if self.closed:
            return
        self.closed = True
        if self.mode == "r":
            return
        if ended:
            self.keep(b"\x00" * (2 * BLOCKSIZE))
            rest = self.offset % RECORDSIZE
            if rest > 0:
                self.keep(b"\x00" * (RECORDSIZE - rest))
        if self.onto != "":
            ttw__native_fs_write_bytes(self.onto, self.whole())

    def close(self: inout[Self]) -> None:
        self.finish(True)

    def getmembers(self) -> borrow[list[TarInfo]]:
        self.check("rwx")
        return self.members

    def getnames(self) -> list[str]:
        self.check("rwx")
        return [member.name for member in self.members]

    def getmember(self, name: str) -> borrow[TarInfo]:
        self.check("rwx")
        wanted = name.rstrip("/")
        for i in range(len(self.members) - 1, -1, -1):
            if self.members[i].name == wanted:
                return self.members[i]
        raise KeyError(f"filename {name!r} not found")

    def described(self: inout[Self], name: str, arcname: str) -> TarInfo | None:
        ttw__native_fs_stat(name, False)
        kind = type_of(ttw__native_fs_stat_part(0))
        if kind == b"":
            return None
        if kind in (CHRTYPE, BLKTYPE):
            raise NotImplementedError(f"typethon does not add the device {name!r} to an archive")
        info = TarInfo(arcname.lstrip("/"))
        info.mode = ttw__native_fs_stat_part(0)
        info.type = kind
        info.uid = ttw__native_fs_stat_part(4)
        info.gid = ttw__native_fs_stat_part(5)
        info.mtime = float(ttw__native_fs_stat_part(9)) + 1e-9 * float(ttw__native_fs_stat_part(10))
        if kind == REGTYPE:
            self.describe_file(info)
        elif kind == SYMTYPE:
            info.linkname = ttw__native_fs_readlink(name)
        if info.uid not in self.unames:
            self.unames[info.uid] = ttw__native_fs_account(info.uid, False)
        if info.gid not in self.gnames:
            self.gnames[info.gid] = ttw__native_fs_account(info.gid, True)
        info.uname = self.unames[info.uid]
        info.gname = self.gnames[info.gid]
        return info

    def describe_file(self: inout[Self], info: inout[TarInfo]) -> None:
        inode = (ttw__native_fs_stat_part(1), ttw__native_fs_stat_part(2))
        first = self.inodes.get(inode, info.name)
        if ttw__native_fs_stat_part(3) > 1 and first != info.name:
            info.type = LNKTYPE
            info.linkname = first
            return
        info.size = ttw__native_fs_stat_part(6)
        self.inodes[inode] = info.name

    def gettarinfo(self: inout[Self], name: str, arcname: str | None = None) -> TarInfo:
        self.check("wx")
        info = self.described(name, name if arcname is None else arcname)
        if info is None:
            raise ValueError(f"{name!r} is a socket, which an archive does not hold")
        return info

    def add(
        self: inout[Self],
        name: str,
        arcname: str | None = None,
        recursive: bool = True,
        *,
        filter: Callable[[own[TarInfo]], TarInfo | None] | None = None,
    ) -> None:
        self.check("wx")
        held = name if arcname is None else arcname
        if absolute(name) == self.name:
            return
        made = self.described(name, held)
        if made is None:
            return
        info = kept_by(made, filter)
        if info is None:
            return
        folder = info.isdir()
        size = info.size if info.isreg() else 0
        content = ttw__native_fs_read_bytes(name) if info.isreg() else b""
        if len(content) < size:
            raise OSError("unexpected end of data")
        self.put(info, content[:size])
        if folder and recursive:
            for part in sorted(os.listdir(name)):
                self.add(os.path.join(name, part), os.path.join(held, part), recursive, filter=filter)

    def addfile(self: inout[Self], tarinfo: TarInfo) -> None:
        self.check("wx")
        if PYTHON >= 313 and tarinfo.isreg() and tarinfo.size != 0:
            raise ValueError("fileobj not provided for non zero-size regular file")
        self.put(copy.deepcopy(tarinfo), b"")

    def addfile_from(self: inout[Self], tarinfo: TarInfo, fileobj: inout[BinaryIO]) -> None:
        self.check("wx")
        content = fileobj.read(tarinfo.size) if tarinfo.size > 0 else b""
        if len(content) < tarinfo.size:
            raise OSError("unexpected end of data")
        self.put(copy.deepcopy(tarinfo), content)

    def put(self: inout[Self], info: own[TarInfo], content: bytes) -> None:
        self.keep(header_bytes(info))
        if len(content) > 0:
            self.keep(filled(content))
        self.members.append(info)

    def link_index(self, name: str, symbolic: bool, offset: int) -> int:
        wanted = normal(name)
        passed = symbolic
        for i in range(len(self.members) - 1, -1, -1):
            if passed and normal(self.members[i].name) == wanted:
                return i
            if self.members[i].offset == offset:
                passed = True
        return -1

    def bytes_at(self, start: int, size: int) -> bytes:
        found = self.data[start : start + size]
        if len(found) < size:
            raise ReadError("unexpected end of data")
        return found

    def contents(self, info: TarInfo, depth: int) -> BinaryIO | None:
        if info.has_data():
            return in_memory(self.bytes_at(info.offset_data, info.size))
        if not info.issym() and not info.islnk():
            return None
        if depth > 900:
            raise RecursionError("maximum recursion depth exceeded")
        wanted = link_name(info.name, info.linkname, info.issym())
        at = self.link_index(wanted, info.issym(), info.offset)
        if at < 0:
            raise KeyError(f"linkname {wanted!r} not found")
        return self.contents(self.members[at], depth + 1)

    def extractfile(self, member: str) -> BinaryIO | None:
        self.check("r")
        return self.contents(self.getmember(member), 0)

    def extractfile_info(self, member: TarInfo) -> BinaryIO | None:
        self.check("r")
        return self.contents(member, 0)

    def place_link(self, plan: Plan, target: str, root: str, trust: str) -> None:
        failed = False
        try:
            if linked(plan, target, root):
                return
        except OSError:
            failed = True
        symbolic = plan.type == SYMTYPE
        wanted = link_name(plan.name, plan.linkname, symbolic)
        at = self.link_index(wanted, symbolic, plan.offset)
        if at >= 0:
            self.place(fallback(plan, self.members[at], root, trust), target, root, trust, True, False)
        elif failed:
            raise ExtractError("unable to resolve link inside archive")
        else:
            raise KeyError(f"linkname {wanted!r} not found")

    def place(self, plan: Plan, target: str, root: str, trust: str, attributes: bool, numeric: bool) -> None:
        above = os.path.dirname(target)
        if above != "" and not os.path.exists(above):
            os.makedirs(above, exist_ok=True)
        if plan.type == DIRTYPE:
            make_folder(target, plan.mode)
        elif plan.type in (SYMTYPE, LNKTYPE):
            self.place_link(plan, target, root, trust)
        elif plan.type in (FIFOTYPE, CHRTYPE, BLKTYPE):
            raise NotImplementedError(f"typethon does not make the special file {plan.name!r}")
        else:
            ttw__native_fs_write_bytes(target, self.bytes_at(plan.start, plan.size))
        if attributes:
            set_attributes(plan, target, numeric, False)

    def extract_one(self, member: TarInfo, path: str, trust: str, attributes: bool, numeric: bool) -> None:
        self.check("r")
        plan = planned(member, path, trust)
        try:
            self.place(plan, os.path.join(path, plan.name).rstrip("/"), path, trust, attributes, numeric)
        except ExtractError:
            return

    def extract_listed(self, chosen: list[TarInfo], path: str, trust: str, numeric: bool) -> None:
        folders: list[tuple[str, int]] = []
        for i in range(len(chosen)):
            folder = chosen[i].isdir()
            if folder:
                folders.append((chosen[i].name, i))
            self.extract_one(chosen[i], path, trust, not folder, numeric)
        for _, at in sorted(folders, key=lambda held: held[0], reverse=True):
            finish_folder(chosen[at], path, trust, numeric)

    def extractall(
        self,
        path: str = ".",
        members: list[TarInfo] | None = None,
        *,
        numeric_owner: bool = False,
        filter: str | None = None,
    ) -> None:
        trust = trusted_as(filter)
        if members is None:
            self.extract_listed(self.members, path, trust, numeric_owner)
        else:
            self.extract_listed(members, path, trust, numeric_owner)

    def extract(
        self,
        member: str,
        path: str = "",
        set_attrs: bool = True,
        *,
        numeric_owner: bool = False,
        filter: str | None = None,
    ) -> None:
        trust = trusted_as(filter)
        self.extract_one(self.getmember(member), path, trust, set_attrs, numeric_owner)

    def extract_info(
        self,
        member: TarInfo,
        path: str = "",
        set_attrs: bool = True,
        *,
        numeric_owner: bool = False,
        filter: str | None = None,
    ) -> None:
        self.extract_one(member, path, trusted_as(filter), set_attrs, numeric_owner)

    def list(self, verbose: bool = True, *, members: list[TarInfo] | None = None) -> None:
        self.check("rwx")
        if members is None:
            print_members(self.members, verbose)
        else:
            print_members(members, verbose)


def made_for(name: str | None, mode: str, packing: str, level: int, layout: int) -> TarFile:
    if layout != PAX_FORMAT and mode != "r":
        raise NotImplementedError("typethon writes an archive in PAX_FORMAT, the default of `tarfile`")
    if packing == "gz" and mode != "r" and (level < -1 or level > 9):
        raise ValueError("Invalid initialization option")
    made = TarFile(None, mode)
    made.gzipped = packing == "gz"
    made.level = level
    if name is not None and name != "":
        made.name = absolute(name)
        made.label = gzip_label(name)
    return made


def open(name: str | None = None, mode: str = "r", *, compresslevel: int = 9, format: int = PAX_FORMAT) -> TarFile:
    if name is None or name == "":
        raise ValueError("nothing to open")
    kind, packing = split_mode(mode)
    made = made_for(name, kind, packing, compresslevel, format)
    if kind == "r":
        made.load(ttw__native_fs_read_bytes(name), packing)
    else:
        made.create(name)
    return made


def name_of(fileobj: BinaryIO, name: str | None) -> str | None:
    if name is not None:
        return name
    try:
        return fileobj.name
    except AttributeError:
        return None


def open__from_buffer(
    fileobj: inout[BinaryIO],
    name: str | None = None,
    mode: str = "r",
    *,
    compresslevel: int = 9,
    format: int = PAX_FORMAT,
) -> TarFile:
    kind, packing = split_mode(mode)
    made = made_for(name_of(fileobj, name), kind, packing, compresslevel, format)
    if kind == "r":
        made.load(fileobj.read(), packing)
    elif packing == "tar":
        made.offset = fileobj.tell()
    return made


def open__store_buffer(tar: inout[TarFile], fileobj: inout[BinaryIO]) -> None:
    tar.close()
    if tar.mode != "r":
        fileobj.write(tar.whole())


def is_tarfile(name: str) -> bool:
    return holds_tar(ttw__native_fs_read_bytes(name))


def is_tarfile__of_buffer(name: inout[BinaryIO]) -> bool:
    before = name.tell()
    data = name.read()
    name.seek(before)
    return holds_tar(data)


__all__ = [
    "AREGTYPE",
    "BLKTYPE",
    "BLOCKSIZE",
    "CHRTYPE",
    "CONTTYPE",
    "DEFAULT_FORMAT",
    "DIRTYPE",
    "ENCODING",
    "FIFOTYPE",
    "GNUTYPE_LONGLINK",
    "GNUTYPE_LONGNAME",
    "GNUTYPE_SPARSE",
    "GNU_FORMAT",
    "LNKTYPE",
    "PAX_FORMAT",
    "RECORDSIZE",
    "REGTYPE",
    "SYMTYPE",
    "USTAR_FORMAT",
    "XGLTYPE",
    "XHDTYPE",
    "AbsoluteLinkError",
    "AbsolutePathError",
    "CompressionError",
    "ExtractError",
    "FilterError",
    "HeaderError",
    "LinkFallbackError",
    "LinkOutsideDestinationError",
    "OutsideDestinationError",
    "ReadError",
    "SpecialFileError",
    "StreamError",
    "TarError",
    "TarFile",
    "TarInfo",
    "is_tarfile",
    "is_tarfile__of_buffer",
    "open",
    "open__from_buffer",
    "open__store_buffer",
]
