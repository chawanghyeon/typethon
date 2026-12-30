mod front;
mod home;
mod make;

pub use front::{Checked, Kind, check_text, checked};
pub use home::Home;
pub use make::{build, build_together};
