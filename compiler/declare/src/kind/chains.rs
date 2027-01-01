use types::syntax::diagnostics::large;

use crate::world::World;

const CHAIN: [&str; 3] = ["__cause__", "__context__", "__suppress_context__"];

impl World<'_> {
    pub fn reads_chains(&self) -> bool {
        let source = self.input.sources.0.get(large(self.input.program.span.file));
        source.is_some_and(|source| CHAIN.iter().any(|name| source.text.contains(name)))
    }
}
