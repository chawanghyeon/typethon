use std::fs;
use std::path::Path;
use std::process::Command;

use toml::{Table, Value};

use crate::crates::{PLAN, table};
use crate::workspace::Problem;
use crate::{Failure, times};

const TAG: &str = "limits";
const RULE: &str = "looser-limit";

pub(crate) fn problems(root: &Path) -> Result<Vec<Problem>, Failure> {
    let known = Command::new("git")
        .args(["rev-parse", "--verify", "--quiet", &format!("refs/tags/{TAG}")])
        .current_dir(root)
        .output()?;
    if !known.status.success() {
        let text = format!("the tag {TAG} is missing: `git fetch --tags`");
        let missing = Problem::new(PLAN, 1, RULE, text);
        return Ok(if times::stage(root)? > 1 { vec![missing] } else { Vec::new() });
    }
    let mut found = against(root, &|path| at_tag(root, path))?;
    let changed = ["diff", "--name-only", "--diff-filter=a", TAG, "--", "tests/limits"];
    let changed = Command::new("git").args(changed).current_dir(root).output()?;
    for path in String::from_utf8(changed.stdout)?.lines() {
        found.push(Problem::new(path, 1, RULE, format!("the example changed since the tag {TAG}")));
    }
    Ok(found)
}

fn at_tag(root: &Path, path: &str) -> Result<String, Failure> {
    let shown = Command::new("git").args(["show", &format!("{TAG}:{path}")]).current_dir(root).output()?;
    if !shown.status.success() {
        return Err(Failure::new(format!("{path} is not in the tag {TAG}")));
    }
    Ok(String::from_utf8(shown.stdout)?)
}

pub(crate) fn against(
    root: &Path,
    before: &dyn Fn(&str) -> Result<String, Failure>,
) -> Result<Vec<Problem>, Failure> {
    let mut found = Vec::new();
    for path in ["limits.toml", "clippy.toml", "deny.toml", "Cargo.toml"] {
        let old: Table = before(path)?.parse()?;
        let new: Table = fs::read_to_string(root.join(path))?.parse()?;
        let (old, new) = match path {
            "Cargo.toml" => (lints(&old), lints(&new)),
            _ => (Value::Table(old), Value::Table(new)),
        };
        looser(path, "", &old, Some(&new), &mut found);
    }
    let old = table(&before(PLAN)?);
    let new = table(&fs::read_to_string(root.join(PLAN))?);
    for (name, uses) in &new {
        if !old.get(name).is_some_and(|allowed| uses.is_subset(allowed)) {
            let text = format!("the row of `{name}` allows more than at the tag");
            found.push(Problem::new(PLAN, 1, RULE, text));
        }
    }
    Ok(found)
}

fn lints(manifest: &Table) -> Value {
    let found = manifest.get("workspace").and_then(|w| w.get("lints"));
    found.cloned().unwrap_or(Value::Boolean(false))
}

fn looser(path: &str, name: &str, old: &Value, new: Option<&Value>, found: &mut Vec<Problem>) {
    if let (Value::Table(old), Some(Value::Table(new))) = (old, new) {
        for (key, value) in old {
            looser(path, &format!("{name}.{key}"), value, new.get(key), found);
        }
        for (key, value) in new.iter().filter(|(key, _)| !old.contains_key(*key)) {
            if path != "Cargo.toml" || !refuses(value) {
                report(path, &format!("{name}.{key}"), found);
            }
        }
    } else if !new.is_some_and(|new| new == old || is_stricter(path, name, old, new)) {
        report(path, name, found);
    }
}

fn is_stricter(path: &str, name: &str, old: &Value, new: &Value) -> bool {
    let counts = path != "deny.toml";
    match (old, new) {
        (Value::Integer(old), Value::Integer(new)) => counts && new < old,
        (Value::Float(old), Value::Float(new)) => counts && new < old,
        (Value::Array(old), Value::Array(new)) => {
            name.ends_with(".allow") && !new.is_empty() && new.iter().all(|item| old.contains(item))
        }
        _ => false,
    }
}

fn report(path: &str, name: &str, found: &mut Vec<Problem>) {
    let text = format!("`{}` is looser than at the tag {TAG}", name.trim_start_matches('.'));
    found.push(Problem::new(path, 1, RULE, text));
}

fn refuses(lint: &Value) -> bool {
    let level = lint.get("level").unwrap_or(lint).as_str();
    matches!(level, Some("deny" | "forbid"))
}
