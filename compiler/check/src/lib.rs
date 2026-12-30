mod args;
mod builtins;
mod calls;
mod evidence;
mod exprs;
mod flow;
mod loops;
mod operators;
mod signatures;
mod stmts;
mod stores;
mod world;

pub use resolve;
pub use world::{Input, check};

pub(crate) struct Failed;

pub(crate) type Checked<T> = Result<T, Failed>;
