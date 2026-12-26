from pathlib import Path

from support.native import clean_output, program_c, run_binary

from typethon import driver

SWAPPED = """#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
static void tt_swap(const char *name) {
    if (!strstr(name, "swapped") || access("moved", F_OK) == 0) return;
    rename("tree/swapped", "moved");
    symlink("../outside", "tree/swapped");
}
static int tt_swapped_openat(int dir, const char *name, int flags, ...) {
    tt_swap(name);
    return openat(dir, name, flags, 0600);
}
static DIR *tt_swapped_opendir(const char *path) {
    tt_swap(path);
    return opendir(path);
}
#define openat tt_swapped_openat
#define opendir tt_swapped_opendir
"""
REMOVING = """import os
import shutil
import sys


def main() -> None:
    os.chdir(sys.argv[1])
    os.makedirs("tree/swapped/inner")
    os.makedirs("outside/kept")
    try:
        shutil.rmtree("tree")
    except OSError as e:
        print("refused")
    print(os.listdir("outside"), os.path.exists("moved/inner"))


if __name__ == "__main__":
    main()
"""


def test_a_folder_that_becomes_a_link_while_it_is_removed_keeps_what_is_outside(tmp_path: Path) -> None:
    header = tmp_path / "swapped.h"
    header.write_text(SWAPPED)
    exe = tmp_path / "removing"
    code = program_c(REMOVING)
    driver.compile_c(code, exe.with_suffix(".c"), [*driver.C_FLAGS, "-include", str(header)], exe)
    assert clean_output(run_binary(exe, str(tmp_path))).splitlines() == ["refused", "['kept'] True"]
