from _system import LINK, done, here, stat_parts, target

__all__ = ["real_path"]


def real_path(text: str, is_strict: bool, allows_missing: bool) -> str:
    rest = [(part, False) for part in reversed(text.split("/"))]
    left = len(rest)
    at = "/" if text.startswith("/") else here()
    seen: dict[str, str] = {}
    while left > 0:
        name, is_link = rest.pop()
        if is_link:
            seen[name] = at
            continue
        left -= 1
        if name == "" or name == ".":
            continue
        if name == "..":
            at = at[: at.rindex("/")] or "/"
            continue
        path = f"{at if at != '/' else ''}/{name}"
        parts = stat_parts(path, False)
        if is_strict and not (allows_missing and parts[0] == -2):
            done(parts[0], path)
        if len(parts) == 1 or parts[0] & 0o170000 != LINK:
            if is_strict and left > 0 and len(parts) > 1 and parts[0] & 0o170000 != 0o040000:
                done(-20, path)
            at = path
            continue
        if path in seen:
            at = seen[path]
            if at == "":
                if is_strict:
                    done(stat_parts(path, True)[0], path)
                at = path
            continue
        aim = target(path)
        seen[path] = ""
        rest.append((path, True))
        more = [(part, False) for part in reversed(aim.split("/"))]
        rest.extend(more)
        left += len(more)
        if aim.startswith("/"):
            at = "/"
    return at
