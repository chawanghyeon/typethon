import json


def make_players(n: int, seed: int) -> str:
    teams = ["red", "blue", "green", "white", "black"]
    rows: list[str] = []
    for i in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        team = teams[seed % len(teams)]
        rows.append(f'{{"name": "player{i}", "team": "{team}", "score": {seed % 10007}, "level": {seed // 7 % 60}}}')
    return "[" + ", ".join(rows) + "]"


def points_by_team(players: list[dict[str, int | str]]) -> dict[str, int]:
    points: dict[str, int] = {}
    for player in players:
        team = player["team"]
        score = player["score"]
        if isinstance(team, str) and isinstance(score, int):
            points[team] = points.get(team, 0) + score
    return points


def main() -> None:
    n_players = 10000
    text = make_players(n_players, 42)
    players: list[dict[str, int | str]] = json.loads(text)
    points = points_by_team(players)
    for team in sorted(points):
        print(team, points[team])
    print(len(text), len(players), players[-1]["name"], players[-1]["level"])


if __name__ == "__main__":
    main()
