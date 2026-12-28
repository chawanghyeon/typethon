from typing import Self

from typethon import inout

LOG: list[str] = []


def note(text: str) -> None:
	word = text.strip()
	LOG.append(word)


def mark(text: str) -> None: LOG.append(text)


def digits(n: int) -> int:
	count = 0
	while n > 0:
		n = n // 10
		count += 1
	return count


def first(words: list[str]) -> str | None:
	for word in words:
		if word: return word  # the first that is written


class Meter:
	level = 1

	def rise(self: inout[Self]) -> None:
		self.level += 1


class Player:
	level = 1

	def __init__(self, name: str) -> None: self.name: str = name

	def win(self: inout[Self]) -> None:
		self.level += 1


class Clock:
	ticks = 0; rate = 3

	def __init__(self, name: str) -> None:
		self.name: str = name

	def tick(self: inout[Self]) -> int:
		self.ticks += self.rate
		return self.ticks


def main() -> None:
	note(" start ")
	mark("end")
	print(LOG, digits(4071), digits(0))
	print(first(["", "b"]), first([]))
	meter = Meter()
	player = Player("ann")
	clock = Clock("wall")
	meter.rise()
	player.win()
	print(meter.level, player.name, player.level, clock.tick(), clock.tick(), clock.name)


if __name__ == "__main__":
	main()
