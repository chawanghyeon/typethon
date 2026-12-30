use syn::visit::{self, Visit};
use syn::{Attribute, ItemStatic, Macro, Meta, StaticMutability, Type};

use crate::functions::line_of;
use crate::workspace::{Problem, Source};

const CELLS: [&str; 10] = [
    "Cell",
    "LazyCell",
    "LazyLock",
    "Mutex",
    "Once",
    "OnceCell",
    "OnceLock",
    "RefCell",
    "RwLock",
    "UnsafeCell",
];

struct State<'a> {
    source: &'a Source,
    problems: Vec<Problem>,
}

pub(crate) fn problems(source: &Source) -> Vec<Problem> {
    let mut found = State { source, problems: Vec::new() };
    found.visit_file(&source.tree);
    found.problems
}

impl State<'_> {
    fn report(&mut self, line: usize, rule: &'static str, text: String) {
        self.problems.push(Problem::new(&self.source.path, line, rule, text));
    }
}

fn holds_cell(kind: &Type) -> bool {
    struct Cells(bool);
    impl<'ast> Visit<'ast> for Cells {
        fn visit_ident(&mut self, name: &'ast proc_macro2::Ident) {
            let name = name.to_string();
            self.0 |= CELLS.contains(&name.as_str()) || name.starts_with("Atomic");
        }
    }
    let mut cells = Cells(false);
    cells.visit_type(kind);
    cells.0
}

impl<'ast> Visit<'ast> for State<'_> {
    fn visit_item_static(&mut self, item: &'ast ItemStatic) {
        if matches!(item.mutability, StaticMutability::Mut(_)) || holds_cell(&item.ty) {
            let text = format!("`{}` can change while the program runs", item.ident);
            self.report(line_of(item), "changeable-global", text);
        }
        visit::visit_item_static(self, item);
    }

    fn visit_macro(&mut self, item: &'ast Macro) {
        if item.path.segments.last().is_some_and(|s| s.ident == "thread_local") {
            let text = "`thread_local!` holds a value that can change".to_owned();
            self.report(line_of(item), "changeable-global", text);
        }
        visit::visit_macro(self, item);
    }

    fn visit_attribute(&mut self, item: &'ast Attribute) {
        if silences(&item.meta) {
            let text = "a lint is obeyed, not switched off".to_owned();
            self.report(line_of(item), "allow", text);
        }
    }
}

fn silences(meta: &Meta) -> bool {
    let path = meta.path();
    if path.is_ident("allow") || path.is_ident("expect") || path.is_ident("warn") {
        return true;
    }
    let Meta::List(list) = meta else { return false };
    path.is_ident("cfg_attr")
        && list
            .tokens
            .clone()
            .into_iter()
            .any(|t| ["allow", "expect", "warn"].contains(&t.to_string().as_str()))
}
