import json


def issue(now, ttl):
    return json.dumps({"exp": now + ttl, "user": "kim"})


def verify(text, now):
    claims = json.loads(text)
    expires = claims.pop("exp")
    if expires <= now:
        return now - expires
    return 0


def main():
    print(verify(issue(10, 5), 12), verify(issue(10, 5), 20))


if __name__ == "__main__":
    main()
