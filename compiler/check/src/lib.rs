mod call;
mod context;
mod expr;
mod fix;
mod own;
mod program;
mod stmt;

pub use declare::name::imports::is_package;
pub use declare::world::Input;
pub use fix::ahead::started;
pub use program::check;
pub use resolve;

use declare::{Checked, Failed};
