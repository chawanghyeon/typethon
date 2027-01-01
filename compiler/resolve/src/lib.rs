mod constants;
mod entry;
mod exports;
mod names;

pub use constants::fold;
pub use names::{Bound, ModuleValue, Resolved, resolve};
pub use types;

use types::syntax::diagnostics::{Diagnostic, Sources};
use types::syntax::{Exprs, Literal};

pub struct Folded<'a> {
    pub exprs: &'a Exprs,
    pub names: &'a dyn Fn(&str) -> Option<Literal>,
    pub allowed: &'static str,
}

pub struct File<'a> {
    pub module: &'a types::syntax::Module,
    pub sources: &'a Sources,
    pub is_program: bool,
    pub errors: Vec<Diagnostic>,
}
