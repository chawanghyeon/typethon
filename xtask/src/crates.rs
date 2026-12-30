use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::Path;

use toml::{Table, Value};

use crate::Failure;
use crate::workspace::{Problem, entries, relative};

pub(crate) const PLAN: &str = "docs/design/rust-compiler.md";
const MAIN: &str = "Cargo.toml";

pub(crate) type Uses = BTreeMap<String, BTreeSet<String>>;

pub(crate) fn table(plan: &str) -> Uses {
    let rows = plan
        .lines()
        .skip_while(|line| *line != "| crate | what it does | may use |")
        .skip(2)
        .take_while(|line| line.starts_with('|'));
    let mut found = Uses::new();
    for row in rows {
        let cells: Vec<&str> = row.split('|').map(str::trim).collect();
        let [_, name, _, uses, _] = cells.as_slice() else {
            continue;
        };
        let name = name.trim_matches('`').to_owned();
        let uses = match *uses {
            "nothing" => BTreeSet::new(),
            "all above" => found.keys().map(|n| last(n).to_owned()).collect(),
            some => some.split(", ").map(str::to_owned).collect(),
        };
        found.insert(name, uses);
    }
    found
}

fn last(path: &str) -> &str {
    path.rsplit('/').next().unwrap_or(path)
}

pub(crate) fn problems(root: &Path) -> Result<Vec<Problem>, Failure> {
    let table = table(&fs::read_to_string(root.join(PLAN))?);
    let mut found = Vec::new();
    let main: Table = fs::read_to_string(root.join(MAIN))?.parse()?;
    let mut folders = entries(&root.join("compiler"))?;
    folders.extend(["sys", "xtask"].map(|name| root.join(name)));
    folders.retain(|folder| folder.is_dir());
    for folder in &folders {
        let name = relative(root, folder);
        let path = format!("{name}/{MAIN}");
        let Some(uses) = table.get(&name) else {
            let text = format!("`{name}` is not in the crate table of {PLAN}");
            found.push(Problem::new(&path, 1, "crate-border", text));
            continue;
        };
        let manifest: Table = fs::read_to_string(folder.join(MAIN))?.parse()?;
        found.extend(borders(&path, &manifest, uses, &main));
        found.extend(lints(&path, &manifest, &main, name == "sys"));
    }
    for name in table.keys().filter(|n| !root.join(n).is_dir()) {
        let text = format!("the crate table names `{name}`, which does not exist");
        found.push(Problem::new(PLAN, 1, "crate-border", text));
    }
    Ok(found)
}

fn borders(path: &str, manifest: &Table, uses: &BTreeSet<String>, main: &Table) -> Vec<Problem> {
    let own = inner(main, &["workspace", "dependencies"]);
    let mut found = Vec::new();
    for (kind, names) in dependencies(manifest) {
        for (name, value) in names {
            let is_own = own.is_some_and(|o| o.contains_key(name)) || value.get("path").is_some();
            if is_own && !uses.contains(name) {
                let text = format!("[{kind}] uses `{name}`, which its row of the crate table does not name");
                found.push(Problem::new(path, 1, "crate-border", text));
            }
            if !is_own && !version(value).starts_with('=') {
                let text = format!("the version of `{name}` is not fixed with `=`");
                found.push(Problem::new(path, 1, "package-version", text));
            }
        }
    }
    found
}

fn version(value: &Value) -> &str {
    let text = value.as_str().or_else(|| value.get("version")?.as_str());
    text.unwrap_or("")
}

fn dependencies(manifest: &Table) -> Vec<(&str, &Table)> {
    let mut found = Vec::new();
    let targets = manifest.get("target").and_then(Value::as_table);
    let inside = targets.into_iter().flat_map(|t| t.values().filter_map(Value::as_table));
    for table in std::iter::once(manifest).chain(inside) {
        for (name, value) in table {
            if name.ends_with("dependencies") {
                found.extend(value.as_table().map(|t| (name.as_str(), t)));
            }
        }
    }
    found
}

fn inner<'a>(table: &'a Table, path: &[&str]) -> Option<&'a Table> {
    path.iter().try_fold(table, |t, name| t.get(*name)?.as_table())
}

fn lints(path: &str, manifest: &Table, main: &Table, may_be_unsafe: bool) -> Option<Problem> {
    let wanted = inner(main, &["workspace", "lints"])?;
    let given = inner(manifest, &["lints"]);
    let same = if may_be_unsafe {
        let mut wanted = wanted.clone();
        if let Some(rust) = wanted.get_mut("rust").and_then(Value::as_table_mut) {
            rust.remove("unsafe_code");
        }
        given == Some(&wanted)
    } else {
        given.and_then(|g| g.get("workspace")) == Some(&Value::Boolean(true))
    };
    let text = "its [lints] are not those of the workspace".to_owned();
    (!same).then(|| Problem::new(path, 1, "lints", text))
}
