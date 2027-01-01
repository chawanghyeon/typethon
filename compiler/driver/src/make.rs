use std::io;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};
use std::thread;

use codegen::{Entry, Unit, chooser, emit};
use store::{Store, key};

use crate::joined::joined;
use crate::units::units;
use crate::{Checked, Home, Kind};

const OPTIONS: [&str; 7] = [
    "-fPIC",
    "-Wno-override-module",
    "-mllvm",
    "-enable-machine-outliner=never",
    "-mllvm",
    "-misched-limit=32",
    "-c",
];
const WORKERS: usize = 4;

#[derive(Clone, Copy, PartialEq)]
pub enum Effort {
    Shipped,
    Quick,
}

impl Effort {
    fn option(self) -> &'static str {
        if self == Self::Shipped { "-O2" } else { "-O0" }
    }
}

fn run(command: &mut Command) -> io::Result<()> {
    let done = command.output()?;
    if done.status.success() {
        return Ok(());
    }
    let told = String::from_utf8_lossy(&done.stderr);
    let name = command.get_program().to_string_lossy();
    Err(io::Error::other(format!("{name} failed:\n{told}")))
}

fn compiler() -> String {
    std::env::var("CC").unwrap_or_else(|_| "clang".to_owned())
}

fn edition(name: &str) -> String {
    const REAL: &str = "/Library/Developer/CommandLineTools/usr/bin/clang";
    let folders = std::env::var_os("PATH").unwrap_or_default();
    let found = std::env::split_paths(&folders).map(|folder| folder.join(name)).find(|path| path.is_file());
    let about = |path: &Path| {
        let about = std::fs::metadata(path).ok()?;
        Some(format!("{} {} {:?}", path.display(), about.len(), about.modified().ok()?))
    };
    format!("{:?} {:?}", found.as_deref().and_then(about), about(Path::new(REAL)))
}

fn object(store: &Store, code: &str, effort: Effort) -> io::Result<PathBuf> {
    let clang = compiler();
    let name = key(&[&edition(&clang), effort.option(), &OPTIONS.join(" "), code]);
    if let Some(path) = store.find(&name) {
        return Ok(path);
    }
    let made = store.unfinished(&name);
    let text = made.with_extension("ll");
    std::fs::write(&text, code)?;
    let done = run(Command::new(&clang).arg(effort.option()).args(OPTIONS).arg(&text).arg("-o").arg(&made));
    std::fs::remove_file(&text)?;
    done?;
    store.keep(&name)
}

fn objects(store: &Store, codes: &[String]) -> io::Result<Vec<PathBuf>> {
    let next = AtomicUsize::new(0);
    let worker = || {
        let mut made = Vec::new();
        while let Some((at, code)) =
            Some(next.fetch_add(1, Relaxed)).and_then(|at| Some((at, codes.get(at)?)))
        {
            made.push((at, object(store, code, Effort::Shipped)?));
        }
        Ok::<_, io::Error>(made)
    };
    let mut made = thread::scope(|scope| {
        let workers: Vec<_> = (0..codes.len().min(WORKERS)).map(|_| scope.spawn(worker)).collect();
        let lost = |_| Err(io::Error::other("a worker ended early"));
        let done = workers.into_iter().map(|worker| worker.join().unwrap_or_else(lost));
        done.collect::<io::Result<Vec<_>>>()
    })?
    .concat();
    made.sort();
    Ok(made.into_iter().map(|(_, path)| path).collect())
}

fn link(home: &Home, objects: &[PathBuf], out: &Path, kind: Kind) -> io::Result<()> {
    let mut command = Command::new(compiler());
    command.args(objects).arg(&home.runtime).arg("-o").arg(out);
    let is_mac = cfg!(target_os = "macos");
    command.arg(if is_mac { "-Wl,-dead_strip" } else { "-Wl,--gc-sections" });
    match (kind, is_mac) {
        (Kind::Module, true) => {
            command.args(["-bundle", "-undefined", "dynamic_lookup"]);
        }
        (Kind::Module, false) => {
            command.arg("-shared");
        }
        (Kind::Program, _) => {}
    }
    if !is_mac {
        command.args(["-lm", "-lpthread", "-ldl"]);
    }
    run(&mut command)
}

fn unit(checked: &Checked) -> Unit<'_> {
    Unit { program: &checked.program, bodies: &checked.bodies, sources: &checked.sources }
}

pub fn build(home: &Home, checked: &Checked, out: &Path, kind: Kind) -> io::Result<()> {
    let missing = if kind == Kind::Module { checked.program.offered.left.clone() } else { Vec::new() };
    if !missing.is_empty() {
        let text = format!(
            "Python cannot be given `{}` yet: a module offers functions, generators, `async` functions, classes, enums, named tuples and exceptions whose parameters, results and fields are numbers, texts, `bytes`, `None`, `Any`, functions, such classes, or lists, tuples, dicts and sets of them; start the name of any other with `_`",
            missing.join("`, `")
        );
        return Err(io::Error::other(text));
    }
    let store = Store::open(&home.cache)?;
    let file = out.file_name().map_or_else(String::new, |name| name.to_string_lossy().into_owned());
    let name = file.split('.').next().unwrap_or_default().to_owned();
    let entry = if kind == Kind::Program { Entry::Main } else { Entry::Module(&name) };
    link(home, &objects(&store, &units(emit(&unit(checked), &entry)))?, out, kind)
}

pub fn build_together(home: &Home, programs: &[&Checked], out: &Path, effort: Effort) -> io::Result<()> {
    let store = Store::open(&home.cache)?;
    let mut names = Vec::new();
    let mut codes = Vec::new();
    for program in programs {
        let text = program.sources.0.first().map_or("", |source| source.text.as_str());
        let name = format!("main_{}", key(&[text]));
        codes.push(emit(&unit(program), &Entry::Named(&name)));
        names.push(name);
    }
    let objects = [object(&store, &joined(&codes), effort)?, object(&store, &chooser(&names), effort)?];
    let shown: Vec<String> = objects.iter().map(|path| path.display().to_string()).collect();
    let runtime = std::fs::metadata(&home.runtime)?.modified()?;
    let made_of = format!("{} {runtime:?}", shown.join(" "));
    let note = out.with_extension("made");
    if out.exists() && std::fs::read_to_string(&note).is_ok_and(|text| text == made_of) {
        return Ok(());
    }
    link(home, &objects, out, Kind::Program)?;
    std::fs::write(note, made_of)
}
