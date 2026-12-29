import argparse


def fetch(repo, workflow=None):
    return f"/repos/{repo}" + (f"/{workflow}" if workflow else "")


def backfill(repo, out, workflow=None):
    print(f"{out}: {repo}")
    return fetch(repo, workflow)


def run(args):
    print(args.history)
    if args.command == "report":
        return 1
    found = backfill(args.repo, args.out, args.workflow)
    print(found)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    filling = commands.add_parser("backfill")
    filling.add_argument("--repo", required=True)
    filling.add_argument("--out", default=".")
    filling.add_argument("--workflow")
    filling.add_argument("--history", default="h")
    report = commands.add_parser("report")
    report.add_argument("history", nargs="+")
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    main(["backfill", "--repo", "a/b"])
