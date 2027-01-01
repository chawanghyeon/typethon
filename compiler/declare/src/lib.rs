pub mod class;
pub mod func;
pub mod kind;
pub mod name;
pub mod read;
pub mod world;

pub use resolve;
pub use types;

pub struct Failed;

pub type Checked<T> = Result<T, Failed>;
