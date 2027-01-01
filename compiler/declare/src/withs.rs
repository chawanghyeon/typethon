pub const EXIT: &str = "__exit__";

pub const EXIT_WAIT: &str = "__aexit__";

pub fn is_exit(name: &str) -> bool {
    matches!(name, EXIT | EXIT_WAIT)
}
