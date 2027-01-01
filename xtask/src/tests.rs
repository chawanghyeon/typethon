use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::Mutex;
use std::thread;

use driver::{
    Applies, Checked, Effort, Home, Kind, Refused, build, build_together, check_text, checked, mended,
};

use crate::workspace::{Problem, entries, relative};
use crate::{Failure, Part, part};

const WORKERS: usize = 4;
const TOGETHER: usize = 16;
const LIST: &str = "tests/new/old.txt";
const CALLERS: &str = "import runpy, sys
sys.path[0] = sys.argv[1]
for name in sys.argv[3:]:
    print('==', name, flush=True)
    runpy.run_path(f'{sys.argv[2]}/{name}.caller')
";

struct Tests {
    ui: Vec<PathBuf>,
    run: Vec<PathBuf>,
    modules: Vec<PathBuf>,
}

fn programs(folder: &Path) -> Result<Vec<PathBuf>, Failure> {
    let mut found = entries(folder)?;
    found.retain(|path| path.extension().is_some_and(|e| e == "py"));
    Ok(found)
}

impl Tests {
    fn find(root: &Path) -> Result<Self, Failure> {
        let new = root.join("tests/new");
        let mut found = Self {
            ui: programs(&new.join("ui"))?,
            run: programs(&new.join("run"))?,
            modules: programs(&new.join("module"))?,
        };
        for line in fs::read_to_string(root.join(LIST))?.lines() {
            let path = root.join("tests").join(line);
            if line.starts_with("ui/") { found.ui.push(path) } else { found.run.push(path) }
        }
        Ok(found)
    }

    fn keep(&mut self, filter: Option<&str>) {
        let Some(filter) = filter else {
            return;
        };
        for paths in [&mut self.ui, &mut self.run, &mut self.modules] {
            paths.retain(|path| path.to_string_lossy().contains(filter));
        }
    }
}

fn spread<T: Send, R: Send>(items: Vec<T>, each: impl Fn(T) -> R + Sync) -> Vec<R> {
    let waiting = Mutex::new(items.into_iter().enumerate());
    let next = || waiting.lock().ok().and_then(|mut waiting| waiting.next());
    let work = || std::iter::from_fn(next).map(|(at, item)| (at, each(item))).collect::<Vec<_>>();
    let mut done: Vec<(usize, R)> = thread::scope(|scope| {
        let running: Vec<_> = (0..WORKERS).map(|_| scope.spawn(work)).collect();
        running.into_iter().filter_map(|lane| lane.join().ok()).flatten().collect()
    });
    done.sort_by_key(|(at, _)| *at);
    done.into_iter().map(|(_, result)| result).collect()
}

fn again(root: &Path, path: &Path) -> PathBuf {
    let tests = root.join("tests");
    match path.strip_prefix(&tests) {
        Ok(old) if !old.starts_with("new") => tests.join("new/old").join(old),
        _ => path.to_owned(),
    }
}

fn printed(root: &Path, path: &Path) -> Result<(PathBuf, String), Failure> {
    let again = again(root, path);
    for stored in [again.with_extension("own"), path.with_extension("out"), again.with_extension("out")] {
        if stored.exists() {
            let text = fs::read_to_string(&stored)?;
            return Ok((stored, text));
        }
    }
    Err(Failure::new(format!("{} has no output; run `cargo xtask bless`", relative(root, path))))
}

fn differs(root: &Path, path: &Path, got: &str) -> Option<Problem> {
    compared(root, (path.to_owned(), fs::read_to_string(path).unwrap_or_default()), got)
}

fn compared(root: &Path, (path, wanted): (PathBuf, String), got: &str) -> Option<Problem> {
    let line = wanted.lines().zip(got.lines()).position(|(a, b)| a != b).unwrap_or(0);
    let text = format!("expected\n{wanted}\nbut got\n{got}");
    (wanted != got).then(|| Problem::new(&relative(root, &path), line + 1, "test", text))
}

fn shown_name(path: &Path) -> String {
    path.file_name().map_or_else(String::new, |name| name.to_string_lossy().into_owned())
}

fn kind_of(name: &str) -> Kind {
    if name.starts_with("module_") { Kind::Module } else { Kind::Program }
}

fn told(home: &Home, path: &Path) -> Result<String, Failure> {
    let name = shown_name(path);
    Ok(check_text(home, &name, &fs::read_to_string(path)?, kind_of(&name)))
}

fn fixed(root: &Path, home: &Home, path: &Path) -> Result<Option<Problem>, Failure> {
    if again(root, path) == path {
        return Ok(None);
    }
    let (name, text) = (shown_name(path), fs::read_to_string(path)?);
    let (got, _) = mended(home, (&name, &text), kind_of(&name), Applies::Unsafe);
    let stored = path.with_extension("fixed");
    let wanted = if stored.exists() { fs::read_to_string(&stored)? } else { text };
    Ok(compared(root, (stored, wanted), &got))
}

fn front(home: &Home, path: &Path, kind: Kind) -> Result<Checked, Failure> {
    checked(home, &shown_name(path), &fs::read_to_string(path)?, kind)
        .map_err(|refused: Refused| Failure::new(refused.text()))
}

fn refused(root: &Path, home: &Home, paths: &[PathBuf]) -> Result<Vec<Problem>, Failure> {
    let told = spread(paths.iter().collect(), |path: &PathBuf| told(home, path));
    let mut found = Vec::new();
    for problem in spread(paths.iter().collect(), |path: &PathBuf| fixed(root, home, path)) {
        found.extend(problem?);
    }
    for (path, text) in paths.iter().zip(told) {
        let written = again(root, path).with_extension("err");
        let wanted = if written.exists() { written } else { path.with_extension("err") };
        found.extend(differs(root, &wanted, &text?));
    }
    Ok(found)
}

fn group(
    root: &Path,
    home: &Home,
    (at, effort): (usize, Effort),
    paths: &[PathBuf],
) -> Result<Vec<Problem>, Failure> {
    let folder = root.join("target/xtask/run");
    fs::create_dir_all(&folder)?;
    let made: Vec<Checked> = paths.iter().map(|p| front(home, p, Kind::Program)).collect::<Result<_, _>>()?;
    let out = folder.join(format!("group{at}"));
    build_together(home, &made.iter().collect::<Vec<_>>(), &out, effort)?;
    let mut found = Vec::new();
    for (number, path) in paths.iter().enumerate() {
        let done = Command::new(&out).arg(number.to_string()).env("TYPETHON_LEAKS", "1").output()?;
        found.extend(compared(root, printed(root, path)?, &ended(&done)));
    }
    Ok(found)
}

fn ended(done: &std::process::Output) -> String {
    let mut shown = String::from_utf8_lossy(&done.stdout).into_owned();
    if !done.status.success() {
        let told = String::from_utf8_lossy(&done.stderr);
        let last = told.lines().last().unwrap_or("");
        let code = done.status.code().map_or_else(|| "a signal".to_owned(), |code| code.to_string());
        shown.push_str(&format!("exit {code}: {last}\n"));
    }
    shown
}

fn ran(root: &Path, home: &Home, paths: &[PathBuf], old: Effort) -> Result<Vec<Problem>, Failure> {
    let new = root.join("tests/new");
    let (own, kept): (Vec<PathBuf>, Vec<PathBuf>) = paths.iter().cloned().partition(|p| p.starts_with(&new));
    let shipped = own.chunks(TOGETHER).map(|paths| (Effort::Shipped, paths));
    let groups = shipped.chain(kept.chunks(TOGETHER).map(|paths| (old, paths))).enumerate().collect();
    let done = spread(groups, |(at, (effort, paths))| group(root, home, (at, effort), paths));
    done.into_iter().collect::<Result<Vec<_>, _>>().map(|all| all.into_iter().flatten().collect())
}

fn python(root: &Path) -> Command {
    let own = root.join(".venv/bin/python");
    if own.exists() { Command::new(own) } else { Command::new("python3") }
}

fn callers(root: &Path, folder: &Path, paths: &[PathBuf]) -> Result<Vec<String>, Failure> {
    let names: Vec<String> = paths.iter().map(|p| shown_name(&p.with_extension(""))).collect();
    let source = root.join("tests/new/module");
    let done = python(root).args(["-B", "-c", CALLERS]).arg(folder).arg(source).args(&names).output()?;
    if !done.status.success() {
        return Err(Failure::new(ended(&done) + &String::from_utf8_lossy(&done.stderr)));
    }
    let whole = String::from_utf8_lossy(&done.stdout).into_owned();
    Ok(whole
        .split("== ")
        .skip(1)
        .map(|text| text.split_once('\n').unwrap_or_default().1.to_owned())
        .collect())
}

fn imported(root: &Path, home: &Home, paths: &[PathBuf]) -> Result<Vec<Problem>, Failure> {
    let folder = root.join("target/xtask/modules");
    fs::create_dir_all(&folder)?;
    let made = spread(paths.iter().collect(), |path: &PathBuf| -> Result<(), Failure> {
        let out = folder.join(shown_name(path)).with_extension("so");
        Ok(build(home, &front(home, path, Kind::Module)?, &out, Kind::Module)?)
    });
    made.into_iter().collect::<Result<Vec<()>, _>>()?;
    let mut found = Vec::new();
    for (path, text) in paths.iter().zip(callers(root, &folder, paths)?) {
        found.extend(differs(root, &path.with_extension("out"), &text));
    }
    Ok(found)
}

pub(crate) fn parts(root: &Path, old: Effort) -> Vec<Part> {
    let home = Home::find();
    let tests = Tests::find(root);
    let (Ok(home), Ok(tests)) = (home, tests) else {
        return vec![part("tests", || {
            Err(Failure::new("the library or the tests cannot be read".to_owned()))
        })];
    };
    vec![
        part("error tests", || refused(root, &home, &tests.ui)),
        part("program tests", || ran(root, &home, &tests.run, old)),
        part("module tests", || imported(root, &home, &tests.modules)),
    ]
}

pub(crate) fn bless(root: &Path, filter: Option<&str>) -> Result<Vec<Problem>, Failure> {
    let home = Home::find()?;
    let mut tests = Tests::find(root)?;
    tests.keep(filter);
    let new = root.join("tests/new");
    for path in tests.ui.iter().filter(|path| path.starts_with(&new)) {
        fs::write(path.with_extension("err"), told(&home, path)?)?;
    }
    for path in tests.ui.iter().filter(|path| !path.starts_with(&new)) {
        let (stored, text) = (again(root, path).with_extension("err"), told(&home, path)?);
        if fs::read_to_string(path.with_extension("err"))? != text {
            fs::create_dir_all(stored.parent().unwrap_or(root))?;
            fs::write(stored, text)?;
        } else if stored.exists() {
            fs::remove_file(stored)?;
        }
    }
    for path in tests.run.iter().filter(|path| path.starts_with(&new) || !path.with_extension("out").exists())
    {
        let stored = again(root, path).with_extension("out");
        fs::create_dir_all(stored.parent().unwrap_or(root))?;
        fs::write(stored, ended(&python(root).arg(path).output()?))?;
    }
    if !tests.modules.is_empty() {
        let source = new.join("module");
        for (path, text) in tests.modules.iter().zip(callers(root, &source, &tests.modules)?) {
            fs::write(path.with_extension("out"), text)?;
        }
    }
    Ok(Vec::new())
}
