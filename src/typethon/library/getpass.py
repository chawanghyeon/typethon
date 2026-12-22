from __future__ import annotations


def getuser() -> str:
    for name in ["LOGNAME", "USER", "LNAME", "USERNAME"]:
        user = ttfs__env(name)
        if user != "":
            return user
    found = ttfs__username()
    if found == "":
        raise OSError("No username set in the environment")
    return found


__all__ = ["getuser"]
