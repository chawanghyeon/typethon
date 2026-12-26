import gc

OBJECTS_BEFORE_COLLECTION = 100_000


def main() -> int:
    gc.set_threshold(OBJECTS_BEFORE_COLLECTION)
    from typethon import cli

    return cli.main()
