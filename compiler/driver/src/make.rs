use std::io;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};
use std::thread;

use codegen::{Entry, Unit, emit};
use store::{Store, key};

use crate::gathered::{How, gathered};
use crate::joined::joined;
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
const WHOLE: usize = 700_000;

#[derive(Clone, Copy, PartialEq)]
pub enum Effort {
    Shipped,
    Quick,
}

impl Effort {
    pub(crate) fn option(self) -> &'static str {
        if self == Self::Shipped { "-O2" } else { "-O0" }
    }
}

pub(crate) fn run(command: &mut Command) -> io::Result<()> {
    let done = command.output()?;
    if done.status.success() {
        return Ok(());
    }
    let told = String::from_utf8_lossy(&done.stderr);
    let name = command.get_program().to_string_lossy();
    Err(io::Error::other(format!("{name} failed:\n{told}")))
}

pub(crate) fn compiler() -> String {
    std::env::var("CC").unwrap_or_else(|_| "clang".to_owned())
}

pub(crate) fn edition(name: &str) -> String {
    const REAL: &str = "/Library/Developer/CommandLineTools/usr/bin/clang";
    let folders = std::env::var_os("PATH").unwrap_or_default();
    let found = std::env::split_paths(&folders).map(|folder| folder.join(name)).find(|path| path.is_file());
    let about = |path: &Path| {
        let about = std::fs::metadata(path).ok()?;
        Some(format!("{} {} {:?}", path.display(), about.len(), about.modified().ok()?))
    };
    format!("{:?} {:?}", found.as_deref().and_then(about), about(Path::new(REAL)))
}

pub(crate) fn object(store: &Store, code: &str, effort: Effort) -> io::Result<PathBuf> {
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

pub(crate) fn objects(
    store: &Store,
    codes: &[String],
    (effort, workers): (Effort, usize),
) -> io::Result<Vec<PathBuf>> {
    let next = AtomicUsize::new(0);
    let worker = || {
        let mut made = Vec::new();
        while let Some((at, code)) =
            Some(next.fetch_add(1, Relaxed)).and_then(|at| Some((at, codes.get(at)?)))
        {
            made.push((at, object(store, code, effort)?));
        }
        Ok::<_, io::Error>(made)
    };
    let mut made = thread::scope(|scope| {
        let workers: Vec<_> = (0..codes.len().min(workers)).map(|_| scope.spawn(worker)).collect();
        let lost = |_| Err(io::Error::other("a worker ended early"));
        let done = workers.into_iter().map(|worker| worker.join().unwrap_or_else(lost));
        done.collect::<io::Result<Vec<_>>>()
    })?
    .concat();
    made.sort();
    Ok(made.into_iter().map(|(_, path)| path).collect())
}

pub(crate) fn link(runtime: &Path, objects: &[PathBuf], out: &Path, kind: Kind) -> io::Result<()> {
    let mut command = Command::new(compiler());
    command.args(objects).arg(runtime).arg("-o").arg(out);
    let is_mac = cfg!(target_os = "macos");
    let unused = if is_mac {
        ["-Wl,-dead_strip", "-Wl,-dead_strip_dylibs"]
    } else {
        ["-Wl,--gc-sections", "-Wl,--as-needed"]
    };
    command.args(unused).arg("-lz");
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

pub(crate) fn unit<'a>(home: &Home, checked: &'a Checked) -> io::Result<Unit<'a>> {
    let made = checked.made(home)?;
    Ok(Unit { program: &made.program, bodies: &made.bodies, sources: &checked.sources })
}

pub(crate) fn unless_made(
    home: &Home,
    of: &[&str],
    out: &Path,
    make: impl FnOnce(&Store) -> io::Result<()>,
) -> io::Result<()> {
    let store = home.store()?;
    let about = || {
        let about = std::fs::metadata(out)?;
        Ok::<_, io::Error>(format!("{} {} {:?}", key(of), about.len(), about.modified()?))
    };
    let note = key(&["made", &std::path::absolute(out)?.display().to_string()]);
    if about().is_ok_and(|now| store.told(&note).is_some_and(|told| told == now)) {
        return Ok(());
    }
    make(store)?;
    store.tell(&note, &about()?)
}

pub(crate) fn runtime_edition(home: &Home) -> io::Result<String> {
    Ok(format!("{} {:?}", home.runtime.display(), std::fs::metadata(&home.runtime)?.modified()?))
}

pub fn build(home: &Home, checked: &Checked, out: &Path, kind: Kind) -> io::Result<()> {
    let of = [checked.key.as_str(), &edition(&compiler()), &runtime_edition(home)?];
    unless_made(home, &of, out, |store| made(home, store, checked, (out, kind)))
}

fn made(home: &Home, store: &Store, checked: &Checked, (out, kind): (&Path, Kind)) -> io::Result<()> {
    let left = &checked.made(home)?.program.offered.left;
    if kind == Kind::Module && !left.is_empty() {
        let text = format!(
            "Python cannot be given `{}` yet: a module offers functions, generators, `async` functions, classes, enums, named tuples and exceptions whose parameters, results and fields are numbers, texts, `bytes`, `None`, `Any`, paths, functions, such classes, or lists, tuples, dicts and sets of them; start the name of any other with `_`",
            left.join("`, `")
        );
        return Err(io::Error::other(text));
    }
    let file = out.file_name().map_or_else(String::new, |name| name.to_string_lossy().into_owned());
    let name = file.split('.').next().unwrap_or_default().to_owned();
    let entry = if kind == Kind::Program { Entry::Main } else { Entry::Module(&name) };
    let code = emit(&unit(home, checked)?, &entry);
    let objects = if code.len() < WHOLE {
        vec![object(store, &code, Effort::Shipped)?]
    } else {
        let how = How { effort: Effort::Shipped, copied: 9000, parts: WORKERS };
        gathered((home, store), &joined(&[code]), &how)?
    };
    link(&home.runtime, &objects, out, kind)
}
