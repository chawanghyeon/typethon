use types::syntax::diagnostics::large;

use crate::world::World;

const CHAIN: [&str; 3] = ["__cause__", "__context__", "__suppress_context__"];

impl World<'_> {
    pub fn reads_chains(&self) -> bool {
        self.sends_chains() || self.names_one(&CHAIN)
    }

    pub fn sends_chains(&self) -> bool {
        !self.input.is_program && self.names_one(&["except"])
    }

    fn names_one(&self, names: &[&str]) -> bool {
        let source = self.input.sources.0.get(large(self.input.program.span.file));
        source.is_some_and(|source| names.iter().any(|name| source.text.contains(name)))
    }
}
