from email.mime.text import MIMEText


def counted(d: dict[str, int]) -> dict[str, int]:
    out: dict[str, int] = {}
    out["a"], out["b"] = d["b"], d["a"] + 1
    d2 = dict(out)
    d2["a"], d2["b"] = d2["b"], d2["a"]
    return {**out, "c": d2["a"]}


def main() -> None:
    print(counted({"a": 1, "b": 5}))
    msg = MIMEText("hi")
    msg["From"], msg["To"] = "a@b.c", "d@e.f"
    print(msg.as_string())


if __name__ == "__main__":
    main()
