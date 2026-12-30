fn special(module: &str) -> bool {
    module == "json" || module.starts_with("json.loads") || module == "builtins"
}

fn other(text: &str) -> bool {
    text == "jsonish"
}
