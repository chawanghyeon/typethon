use std::collections::BTreeSet;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

use crate::Failure;
use crate::kept::Kept;
use crate::workspace::{Problem, files};

pub(crate) fn run(root: &Path, program: &str, args: &[&str]) -> Result<Vec<Problem>, Failure> {
    let ended = Command::new(program)
        .args(args)
        .current_dir(root)
        .env("CARGO_TARGET_DIR", cargo_folder(root))
        .output()?;
    if ended.status.success() {
        return Ok(Vec::new());
    }
    let mut text = String::from_utf8_lossy(&ended.stdout).into_owned();
    text.push_str(&String::from_utf8_lossy(&ended.stderr));
    let name = args.first().map_or(program, |first| *first);
    let text = format!("{program} {name} fails\n{text}");
    Ok(vec![Problem::new(program, 1, "tool", text)])
}

pub(crate) fn format(root: &Path) -> Result<Vec<Problem>, Failure> {
    run(root, "cargo", &["fmt", "--all", "--check"])
}

pub(crate) fn clippy(root: &Path) -> Result<Vec<Problem>, Failure> {
    run(root, "cargo", &["clippy", "--quiet", "--locked", "--workspace", "--all-targets"])
}

fn cargo_folder(root: &Path) -> PathBuf {
    root.join("target")
}

const DENY: [&str; 7] = ["deny", "--offline", "--locked", "check", "bans", "licenses", "sources"];

pub(crate) fn packages(root: &Path, kept: &Kept) -> Result<Vec<Problem>, Failure> {
    let mut read = vec![root.join("deny.toml"), root.join("Cargo.lock"), root.join("Cargo.toml")];
    for folder in ["compiler", "sys", "xtask"] {
        read.extend(files(&root.join(folder), "toml")?);
    }
    read.push(root.join("xtask/src/tools.rs"));
    kept.unless_passed("packages", &read, || run(root, "cargo", &DENY))
}

pub(crate) fn refused(root: &Path, kept: &Kept) -> Result<Vec<Problem>, Failure> {
    let mut read = vec![root.join("deny.toml"), root.join("Cargo.toml"), root.join("clippy.toml")];
    read.extend(["rust-toolchain.toml", "xtask/src/tools.rs"].map(|name| root.join(name)));
    let folder = root.join("tests/limits/tools");
    for suffix in ["rs", "toml", "txt", "lock"] {
        read.extend(files(&folder, suffix)?);
    }
    kept.unless_passed("refused", &read, || {
        let mut found = refused_by(root, "clippy", &["clippy", "--quiet", "--offline"])?;
        found.extend(refused_by(root, "deny", &DENY)?);
        Ok(found)
    })
}

fn refused_by(root: &Path, name: &str, args: &[&str]) -> Result<Vec<Problem>, Failure> {
    let from = root.join("tests/limits/tools").join(name);
    let copy = root.join("target/xtask").join(name);
    prepare(root, &from, &copy)?;
    let ended = Command::new("cargo")
        .args(args)
        .current_dir(&copy)
        .env("CARGO_TARGET_DIR", root.join("target/xtask/refused"))
        .output()?;
    let mut shown = String::from_utf8_lossy(&ended.stdout).into_owned();
    shown.push_str(&String::from_utf8_lossy(&ended.stderr));
    let wanted = fs::read_to_string(from.join("refused.txt"))?;
    let missing: BTreeSet<&str> = wanted.lines().filter(|line| !shown.contains(line)).collect();
    Ok(missing
        .into_iter()
        .map(|line| {
            let text = format!("cargo {name} does not refuse the example of `{line}`\n{shown}");
            Problem::new(&format!("tests/limits/tools/{name}"), 1, "limit-test", text)
        })
        .collect())
}

fn prepare(root: &Path, from: &Path, copy: &Path) -> Result<(), Failure> {
    if copy.exists() {
        fs::remove_dir_all(copy)?;
    }
    let read: Vec<PathBuf> = [files(from, "rs")?, files(from, "toml")?, files(from, "lock")?].concat();
    for path in read {
        let to = copy.join(path.strip_prefix(from)?);
        if let Some(parent) = to.parent() {
            fs::create_dir_all(parent)?;
        }
        fs::copy(&path, to)?;
    }
    for name in ["clippy.toml", "deny.toml"] {
        fs::copy(root.join(name), copy.join(name))?;
    }
    let main = fs::read_to_string(root.join("Cargo.toml"))?;
    let (_, rest) = main.split_once("[workspace.lints.rust]").unwrap_or_default();
    let lints = rest.split("[profile").next().unwrap_or_default();
    let own = fs::read_to_string(copy.join("Cargo.toml"))?;
    fs::write(copy.join("Cargo.toml"), format!("{own}\n[workspace.lints.rust]{lints}"))?;
    Ok(())
}
