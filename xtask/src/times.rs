use std::fs;
use std::path::Path;

use crate::limits::Limits;
use crate::workspace::Problem;
use crate::{Failure, crates};

pub(crate) fn stage(root: &Path) -> Result<usize, Failure> {
    let plan = fs::read_to_string(root.join(crates::PLAN))?;
    let (_, state) = plan.split_once("## State").unwrap_or_default();
    let done = state.lines().filter(|line| line.split('|').nth(2).is_some_and(|cell| cell.trim() == "done"));
    Ok(done.count() + 1)
}

pub(crate) fn over(root: &Path, limits: &Limits, name: &str, seconds: f64) -> Result<Vec<Problem>, Failure> {
    let most = limits.seconds(stage(root)?.max(2), name).unwrap_or(0.0);
    let text = format!("`{name}` took {seconds:.2} s, at most {most} s");
    let found = Problem::new("limits.toml", 1, "time", text);
    Ok(if seconds > most { vec![found] } else { Vec::new() })
}
