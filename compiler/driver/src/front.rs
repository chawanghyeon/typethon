use check::Input;
use diagnostics::{Diagnostic, Sources};
use mir::Body;
use types::Program;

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
    let module = syntax::read(0, text).map_err(|error| vec![error])?;
    let modules = home.imported(&module, sources).map_err(|error| vec![error])?;
    let is_program = kind == Kind::Program;
    let home_of = |name: &str| home.home_of(name);
    let input = Input {
        sources,
        program: &module,
        library: &home.library,
        modules: &modules,
        is_program,
        home_of: &home_of,
    };
    let mut program = check::check(input)?;
    let bodies: Vec<Body> = program.functions.iter().map(|function| mir::build(&program, function)).collect();
    let (order, mut errors) = borrow::check(&bodies, &program, sources);
    if errors.is_empty() {
        program.ends = order;
        let (classes, values) = (&program.classes, program.values.as_slice());
        let bodies = bodies.into_iter().map(|body| mir::elaborate(body, classes, values)).collect();
        return Ok((program, bodies));
    }
    errors.sort_by_key(|error| error.span);
    Err(errors)
}
