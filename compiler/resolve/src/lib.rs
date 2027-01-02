mod constants;
mod entry;
mod exports;
mod names;
mod runs;

pub use constants::fold;
pub use names::{Bound, ModuleValue, Resolved, resolve};
pub use runs::Load;
pub use types;
pub use types::syntax::FORMS;

use types::syntax::diagnostics::{Diagnostic, Sources};
use types::syntax::{Exprs, Literal};

pub struct Folded<'a> {
    pub exprs: &'a Exprs,
    pub names: &'a dyn Fn(&str) -> Option<Literal>,
    pub allowed: &'static str,
}

type Defines<'a> = Box<dyn Fn(&str, &str) -> bool + 'a>;

pub struct File<'a> {
    pub module: &'a types::syntax::Module,
    pub sources: &'a Sources,
    pub is_program: bool,
    pub defines: Defines<'a>,
    pub errors: Vec<Diagnostic>,
}
