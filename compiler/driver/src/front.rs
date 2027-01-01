use check::Input;
use diagnostics::{Code, Diagnostic, Fix, Sources, Span, large};
use mir::Body;
use syntax::Module;
use types::{FuncId, Function, Program, Type};

use crate::Home;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    Program,
    Module,
}

pub struct Checked {
    pub(crate) program: Program,
    pub(crate) bodies: Vec<Body>,
    pub(crate) sources: Sources,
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

pub fn checked(home: &Home, path: &str, text: &str, kind: Kind) -> Result<Checked, Refused> {
    let mut sources = home.sources(path, text);
    match stages(home, &mut sources, kind) {
        Ok((program, bodies)) => Ok(Checked { program, bodies, sources }),
        Err(errors) => Err(Refused { errors, sources }),
    }
}

pub fn check_text(home: &Home, path: &str, text: &str, kind: Kind) -> String {
    checked(home, path, text, kind).err().map_or_else(String::new, |refused| refused.text())
}

pub(crate) fn stages(
    home: &Home,
    sources: &mut Sources,
    kind: Kind,
) -> Result<(Program, Vec<Body>), Vec<Diagnostic>> {
    let text = sources.0.first().map_or("", |source| source.text.as_str());
    let mut module = syntax::read(0, text).map_err(|error| vec![error])?;
    let is_program = kind == Kind::Program;
    let modules = home.imported(&module, sources, is_program).map_err(|error| vec![error])?;
    let home_of = |name: &str| home.home_of(name);
    if !is_program {
        let has = |name: &str| home_of(name).is_some_and(|home| *home == *name);
        module.packages_loaded(|name| check::is_package(name) && !has(name));
    }
    let input = Input {
        sources,
        program: &module,
        library: &home.library,
        modules: &modules,
        is_program,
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
        return Ok((program, bodies));
    }
    for error in errors.iter_mut().filter(|e| e.code == Code::UnboundVariable && e.fix.is_none()) {
        error.fix = starts_none(&module, sources, &program, error.span);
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
