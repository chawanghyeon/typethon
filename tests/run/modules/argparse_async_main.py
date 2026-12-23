import argparse
import asyncio


async def report(command: str, since: str | None, level: int) -> None:
    await asyncio.sleep(0)
    print(command, since, level)


async def main() -> None:
    parser = argparse.ArgumentParser(prog="notes")
    parser.add_argument("--level", type=int, default=2)
    commands = parser.add_subparsers(dest="command", required=True)
    notes = commands.add_parser("notes", help="print the notes")
    notes.add_argument("--since", metavar="TAG")
    commands.add_parser("next", help="print the next version")
    commands.add_parser("authors")
    for line in [["notes", "--since", "v1"], ["--level", "3", "next"], ["authors"], ["other"]]:
        try:
            args = parser.parse_args(line)
            await report(args.command, args.since if args.command == "notes" else None, args.level)
        except SystemExit:
            print("stopped")
    parser.print_usage()


if __name__ == "__main__":
    asyncio.run(main())
