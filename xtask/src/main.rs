mod crates;
mod examples;
mod frozen;
mod functions;
mod kept;
mod limits;
mod linux;
mod names;
mod same;
mod speed;
mod state;
mod tests;
mod times;
mod tokens;
mod tools;
mod unused;
mod workspace;

use std::error::Error;
use std::fmt::{self, Display};
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode};
use std::thread;
use std::time::Instant;

use driver::Effort;
use kept::Kept;
use limits::Limits;
use workspace::{Problem, Workspace};

#[derive(Debug)]
pub(crate) struct Failure(String);

impl Failure {
    pub(crate) fn new(text: String) -> Self {
        Self(text)
    }
}

impl Display for Failure {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl<E: Error> From<E> for Failure {
    fn from(error: E) -> Self {
        Self(error.to_string())
    }
}

struct Part {
    name: &'static str,
    seconds: f64,
    problems: Vec<Problem>,
}

fn part(name: &'static str, check: impl FnOnce() -> Result<Vec<Problem>, Failure>) -> Part {
    let start = Instant::now();
    let problems = check().unwrap_or_else(|failure| vec![Problem::new(name, 1, "failure", failure.0)]);
    Part { name, seconds: start.elapsed().as_secs_f64(), problems }
}

pub(crate) fn sources(space: &Workspace, limits: &Limits) -> Result<Vec<Problem>, Failure> {
    let mut found = space.problems.clone();
    for source in &space.sources {
        found.extend(functions::problems(source, limits));
        found.extend(state::problems(source));
    }
    found.extend(names::problems(space)?);
    found.extend(same::problems(space, limits));
    found.extend(unused::problems(space)?);
    Ok(found)
}

fn built(root: &Path) -> Part {
    part("compiler", || {
        tools::run(root, "cargo", &["build", "--quiet", "--package", "cli", "--package", "sys"])
    })
}

fn check(root: &Path, limits: &Limits) -> Vec<Part> {
    let kept = Kept { folder: root.join("target/xtask/passed") };
    thread::scope(|scope| {
        let clippy = scope.spawn(|| part("clippy", || tools::clippy(root)));
        let format = scope.spawn(|| part("format", || tools::format(root)));
        let packages = scope.spawn(|| part("packages", || tools::packages(root, &kept)));
        let mut parts = vec![
            part("sources", || sources(&Workspace::read(root)?, limits)),
            part("crates", || crates::problems(root)),
            part("frozen", || frozen::problems(root)),
            part("limit tests", || examples::problems(root, limits)),
            part("tool limit tests", || tools::refused(root, &kept)),
        ];
        parts.push(built(root));
        parts.extend(tests::parts(root, Effort::Quick));
        parts.extend([clippy, format, packages].into_iter().filter_map(|p| p.join().ok()));
        parts
    })
}

fn told(parts: &[Part]) -> bool {
    for part in parts {
        println!("{:18} {:6.2} s", part.name, part.seconds);
    }
    for problem in parts.iter().flat_map(|part| &part.problems) {
        println!("{}", problem.shown());
    }
    parts.iter().all(|part| part.problems.is_empty())
}

fn main() -> ExitCode {
    let start = Instant::now();
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let root = root.parent().unwrap_or(&root);
    let _ = Command::new("renice").args(["-n", "10", "-p", &std::process::id().to_string()]).output();
    let limits = match Limits::read(root) {
        Ok(limits) => limits,
        Err(failure) => {
            println!("{failure}");
            return ExitCode::FAILURE;
        }
    };
    let mut words = std::env::args().skip(1);
    let parts = match words.next().as_deref() {
        Some("bless") => vec![built(root), part("bless", || tests::bless(root, words.next().as_deref()))],
        Some("tests") => std::iter::once(built(root)).chain(tests::parts(root, Effort::Shipped)).collect(),
        Some("linux") => vec![part("linux", || linux::problems(root))],
        Some("times") => vec![built(root), part("times", || speed::problems(root, &limits))],
        _ => committed(root, &limits, start),
    };
    if told(&parts) { ExitCode::SUCCESS } else { ExitCode::FAILURE }
}

fn committed(root: &Path, limits: &Limits, start: Instant) -> Vec<Part> {
    let mut parts = check(root, limits);
    let seconds = start.elapsed().as_secs_f64();
    parts.push(Part { seconds, ..part("commit", || times::over(root, limits, "commit", seconds)) });
    parts
}
