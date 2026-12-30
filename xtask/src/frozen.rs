use std::fs;
use std::path::Path;
use std::process::Command;

use toml::{Table, Value};

use crate::Failure;
use crate::crates::{PLAN, table};
use crate::workspace::Problem;

const TAG: &str = "limits";
const RULE: &str = "looser-limit";

pub(crate) fn problems(root: &Path) -> Result<Vec<Problem>, Failure> {
    let known = Command::new("git")
        .args(["rev-parse", "--verify", "--quiet", &format!("refs/tags/{TAG}")])
        .current_dir(root)
        .output()?;
    if !known.status.success() {
        return Ok(Vec::new());
    }
    against(root, &|path| at_tag(root, path))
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
    let kept = match (old, new) {
        (Value::Table(old), Some(Value::Table(new))) => {
            for (key, value) in old {
                looser(path, &format!("{name}.{key}"), value, new.get(key), found);
            }
            new.keys().all(|key| old.contains_key(key) || path == "Cargo.toml")
        }
        (Value::Array(old), Some(Value::Array(new))) => new.iter().all(|item| old.contains(item)),
        (Value::Integer(old), Some(Value::Integer(new))) => new <= old,
        (Value::Float(old), Some(Value::Float(new))) => new <= old,
        (old, new) => new == Some(old),
    };
    if !kept {
        let text = format!("`{}` is looser than at the tag {TAG}", name.trim_start_matches('.'));
        found.push(Problem::new(path, 1, RULE, text));
    }
}
