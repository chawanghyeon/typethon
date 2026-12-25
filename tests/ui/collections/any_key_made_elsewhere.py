from typing import Any


def parcels(names: list[str]) -> list[dict[str, Any]]:
    return [{"label": name.upper(), "weight": len(name) * 1.5} for name in names]


def report(rows: list[dict[str, Any]]) -> None:
    ranked = sorted(rows, key=lambda row: row["weight"], reverse=True)
    print([row["label"] for row in ranked])
    print(sum(row["weight"] for row in rows))


def newest(posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(posts, key=lambda post: post["created"] or "")


def ordered(posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(posts, key=lambda post: (post.get("likes", 0), post.get("title", "")))


def main() -> None:
    report(parcels(["ab", "abcd"]))
    posts: list[dict[str, Any]] = [{"created": "2024", "likes": 2, "title": "b"}]
    print(newest(posts), ordered(posts))


if __name__ == "__main__":
    main()
