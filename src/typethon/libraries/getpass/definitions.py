from __future__ import annotations


def getuser() -> str:
    for name in ["LOGNAME", "USER", "LNAME", "USERNAME"]:
        user = ttw__native_fs_env(name)
        if user != "":
            return user
    found = ttw__native_fs_username()
    if found == "":
        raise OSError("No username set in the environment")
    return found


__all__ = ["getuser"]
