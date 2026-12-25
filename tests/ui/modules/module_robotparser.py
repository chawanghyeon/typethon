from urllib.robotparser import RobotFileParser


def allowed(text: str, url: str) -> bool:
    rules = RobotFileParser()
    rules.parse(text.splitlines())
    return rules.can_fetch("bot", url)
