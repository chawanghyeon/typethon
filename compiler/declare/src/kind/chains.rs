use types::syntax::diagnostics::large;

use crate::name::names::functions;
use crate::world::World;

const CHAIN: [&str; 7] = [
    "__cause__",
    "__context__",
    "__suppress_context__",
    "exc_info",
    ".exception(",
    "format_exc",
    "print_exc",
];

impl World<'_> {
    pub fn reads_chains(&self) -> bool {
        self.sends_chains() || self.names_one(&CHAIN)
    }

    pub fn sends_chains(&self) -> bool {
        !self.input.is_program && self.names_one(&["except"])
    }

    pub fn starts_coroutines(&self) -> bool {
        let text = |home: usize| {
            let source = self.input.sources.0.get(large(self.units[home].module.span.file));
            source.is_some_and(|source| source.text.contains(functions::OUTSIDE_COROUTINE.text()))
        };
        self.modules.values().any(|home| text(*home))
    }

    fn names_one(&self, names: &[&str]) -> bool {
        let source = self.input.sources.0.get(large(self.input.program.span.file));
        source.is_some_and(|source| names.iter().any(|name| source.text.contains(name)))
    }
}
