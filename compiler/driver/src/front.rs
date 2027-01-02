use std::io;
use std::path::Path;
use std::sync::OnceLock;

use check::Input;
use diagnostics::{Code, Diagnostic, Fix, Sources, Span, large};
use mir::Body;
use store::key;
use syntax::{Around, Module, Name};
use types::{FuncId, Function, Program, Type};

use crate::Home;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    Program,
    Module,
}

pub(crate) struct Made {
    pub(crate) program: Program,
    pub(crate) bodies: Vec<Body>,
}

pub struct Checked {
    pub(crate) key: String,
    pub(crate) sources: Sources,
    kind: Kind,
    made: OnceLock<Made>,
}

impl Checked {
    pub(crate) fn made(&self, home: &Home) -> io::Result<&Made> {
        if let Some(made) = self.made.get() {
            return Ok(made);
        }
        let own = self.sources.0.first().map_or(("", ""), |own| (own.path.as_str(), own.text.as_str()));
        let mut sources = home.sources(own.0, own.1);
        let made = read(home, &mut sources, self.kind).and_then(|read| analysed(home, &sources, &read));
        let made = made.map_err(|errors| io::Error::other(diagnostics::shown(&errors, &sources)))?;
        Ok(self.made.get_or_init(|| made))
    }
}

pub struct Refused {
    errors: Vec<Diagnostic>,
    sources: Sources,
}

impl Refused {
    pub fn text(&self) -> String {
        diagnostics::shown(&self.errors, &self.sources)
    }

    pub fn json(&self) -> String {
        diagnostics::json(&self.errors, &self.sources)
    }
}

struct Read {
    kind: Kind,
    module: Module,
    modules: Vec<(Name, Module)>,
}

fn key_of(home: &Home, sources: &Sources, kind: Kind) -> String {
    let path = Path::new(sources.0.first().map_or("", |source| source.path.as_str()));
    let names = own_names(path, kind == Kind::Program);
    let own = sources.0.iter().enumerate().filter(|(at, _)| !(1..=home.library.len()).contains(at));
    let own = own.flat_map(|(_, source)| [source.path.as_str(), source.text.as_str()]);
    let kind = if kind == Kind::Program { "program" } else { "module" };
    let first = ["passed", home.edition(), kind].into_iter().chain(names.iter().map(|(_, text)| &**text));
    let all: Vec<&str> = first.chain(own).collect();
    key(&all)
}

pub fn checked(home: &Home, path: &str, text: &str, kind: Kind) -> Result<Checked, Refused> {
    let mut sources = home.sources(path, text);
    let read = match read(home, &mut sources, kind) {
        Ok(read) => read,
        Err(errors) => return Err(Refused { errors, sources }),
    };
    let key = key_of(home, &sources, kind);
    let store = home.store().ok();
    if store.is_some_and(|store| store.find(&key).is_some()) {
        return Ok(Checked { key, sources, kind, made: OnceLock::new() });
    }
    match analysed(home, &sources, &read) {
        Ok(made) => {
            let _ = store.map(|store| store.tell(&key, ""));
            Ok(Checked { key, sources, kind, made: OnceLock::from(made) })
        }
        Err(errors) => Err(Refused { errors, sources }),
    }
}

pub fn check_text(home: &Home, path: &str, text: &str, kind: Kind) -> String {
    checked(home, path, text, kind).err().map_or_else(String::new, |refused| refused.text())
}

pub(crate) fn stages(home: &Home, sources: &mut Sources, kind: Kind) -> Result<Made, Vec<Diagnostic>> {
    let read = read(home, sources, kind)?;
    analysed(home, sources, &read)
}

fn own_names(path: &Path, is_program: bool) -> Vec<(&'static str, Name)> {
    let whole = std::path::absolute(path).unwrap_or_else(|_| path.to_path_buf());
    if is_program {
        let file = whole.display().to_string();
        return vec![("__name__", "__main__".into()), ("__file__", file.into())];
    }
    let mut name = whole.file_stem().unwrap_or_default().to_string_lossy().into_owned();
    for folder in whole.ancestors().skip(1).take_while(|folder| folder.join("__init__.py").is_file()) {
        name = format!("{}.{name}", folder.file_name().unwrap_or_default().to_string_lossy());
    }
    vec![("__name__", name.into())]
}

fn read(home: &Home, sources: &mut Sources, kind: Kind) -> Result<Read, Vec<Diagnostic>> {
    let text = sources.0.first().map_or("", |source| source.text.as_str());
    let is_program = kind == Kind::Program;
    let around = Around { text_of: &|name| home.text_of(name, is_program).map(|(_, text)| text), is_program };
    let mut module = syntax::read_around(0, text, &around).map_err(|error| vec![error])?;
    let modules = home.imported(&module, sources, &around).map_err(|error| vec![error])?;
    if !is_program {
        let has = |name: &str| home.home_of(name).is_some_and(|home| *home == *name);
        module.packages_loaded(|name| check::is_package(name) && !has(name));
    }
    module.stand_around(&modules);
    let path = Path::new(sources.0.first().map_or("", |source| source.path.as_str()));
    module.told_names(&own_names(path, is_program));
    Ok(Read { kind, module, modules })
}

fn analysed(
    home: &Home,
    sources: &Sources,
    Read { kind, module, modules }: &Read,
) -> Result<Made, Vec<Diagnostic>> {
    let home_of = |name: &str| home.home_of(name);
    let input = Input {
        sources,
        program: module,
        library: &home.library,
        modules,
        is_program: *kind == Kind::Program,
        home_of: &home_of,
    };
    let (program, mut errors) = check::check(input);
    let Some(mut program) = program else {
        return Err(errors);
    };
    let bodies: Vec<Body> = program.functions.iter().map(|function| mir::build(&program, function)).collect();
    let (order, wrong) = borrow::check(&bodies, &program, sources);
    errors.extend(wrong);
    let is_own = |error: &Diagnostic| !(1..=home.library.len()).contains(&large(error.span.file));
    if errors.iter().any(is_own) {
        errors.retain(is_own);
    }
    if errors.is_empty() {
        program.ends = order;
        let (classes, values) = (&program.classes, program.values.as_slice());
        let bodies = bodies.into_iter().map(|body| mir::elaborate(body, classes, values)).collect();
        return Ok(Made { program, bodies });
    }
    for error in errors.iter_mut().filter(|e| e.code == Code::UnboundVariable && e.fix.is_none()) {
        error.fix = starts_none(module, sources, &program, error.span);
    }
    errors.sort_by_key(|error| error.span);
    Err(errors)
}

fn starts_none(module: &Module, sources: &Sources, program: &Program, span: Span) -> Option<Fix> {
    let start = |id: FuncId| program.signatures.get(diagnostics::large(id.0)).map(|one| one.span);
    let around = |id| start(id).filter(|one| one.file == span.file && one.start <= span.start);
    let name = sources.text(span);
    let holds = |one: &&Function| one.locals.iter().any(|local| *local.name == *name);
    let function = program.functions.iter().filter(holds).filter(|one| around(one.id).is_some());
    let function = function.max_by_key(|one| start(one.id).map(|span| span.start))?;
    let mut kinds = function.locals.iter().filter(|local| *local.name == *name).map(|local| &local.kind);
    let kind = kinds.next().filter(|kind| !kind.members().contains(&Type::None))?;
    let is_one = kinds.all(|other| other == kind);
    is_one.then(|| check::started(module, sources, (name, &kind.to_string()), span)).flatten()
}
