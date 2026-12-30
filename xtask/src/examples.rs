use std::fs;
use std::path::Path;

use crate::limits::Limits;
use crate::workspace::{Problem, Workspace, entries, relative};
use crate::{Failure, crates, frozen, sources, times};

pub(crate) fn problems(root: &Path, limits: &Limits) -> Result<Vec<Problem>, Failure> {
    let mut found = Vec::new();
    for folder in entries(&root.join("tests/limits/sources"))? {
        let shown = shown(&folder, limits)?;
        let expected = folder.join("refused.txt");
        let wanted = fs::read_to_string(&expected).unwrap_or_default();
        if shown != wanted || shown.is_empty() {
            let text = format!("expected\n{wanted}\nbut the checks say\n{shown}");
            found.push(Problem::new(&relative(root, &expected), 1, "limit-test", text));
        }
    }
    Ok(found)
}

fn shown(folder: &Path, limits: &Limits) -> Result<String, Failure> {
    let space = Workspace::read(folder)?;
    let mut found = sources(&space, limits)?;
    if folder.join(crates::PLAN).exists() {
        found.extend(crates::problems(folder)?);
    }
    let before = folder.join("before");
    if before.exists() {
        let old = |path: &str| Ok(fs::read_to_string(before.join(path))?);
        found.extend(frozen::against(folder, &old)?);
    }
    if let Ok(took) = fs::read_to_string(folder.join("took.txt")) {
        for (name, seconds) in took.lines().filter_map(|line| line.split_once(' ')) {
            found.extend(times::over(folder, limits, name, seconds.parse()?)?);
        }
    }
    found.sort();
    Ok(found.iter().map(|p| p.shown() + "\n").collect())
}
