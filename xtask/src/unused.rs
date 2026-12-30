use std::collections::{HashMap, HashSet};
use std::io;

use syn::visit::{self, Visit};
use syn::{Field, ImplItemFn, Item, Variant, Visibility};

use crate::functions::line_of;
use crate::workspace::{Problem, Source, Workspace, files};

struct Public<'a> {
    source: &'a Source,
    names: Vec<(String, usize)>,
    variants: Vec<(String, usize)>,
}

struct Uses {
    by_owner: HashMap<String, HashSet<String>>,
    counts: HashMap<String, usize>,
    library: HashSet<String>,
}

pub(crate) fn problems(space: &Workspace) -> io::Result<Vec<Problem>> {
    let uses = uses(space)?;
    let mut found = Vec::new();
    for source in &space.sources {
        let mut public = Public { source, names: Vec::new(), variants: Vec::new() };
        public.visit_file(&source.tree);
        for (name, line) in &public.names {
            if !uses.outside(source.owner(), name) {
                let text = format!("no other crate uses `{name}`");
                found.push(Problem::new(&source.path, *line, "unused", text));
            }
        }
        for (name, line) in &public.variants {
            if uses.counts.get(name).copied().unwrap_or(0) < 2 {
                let text = format!("nothing uses the variant `{name}`");
                found.push(Problem::new(&source.path, *line, "unused", text));
            }
        }
    }
    Ok(found)
}

fn uses(space: &Workspace) -> io::Result<Uses> {
    let mut found = Uses { by_owner: HashMap::new(), counts: HashMap::new(), library: HashSet::new() };
    for source in &space.sources {
        let names = found.by_owner.entry(source.owner().to_owned()).or_default();
        for token in source.tokens.names() {
            names.insert(token.text.clone());
            *found.counts.entry(token.text.clone()).or_default() += 1;
        }
        for token in source.tokens.literals() {
            names.extend(words(&token.text));
        }
    }
    for path in files(&space.root.join("library"), "py")? {
        found.library.extend(words(&std::fs::read_to_string(path)?));
    }
    Ok(found)
}

fn words(text: &str) -> impl Iterator<Item = String> {
    text.split(|c: char| !c.is_alphanumeric() && c != '_').filter(|word| !word.is_empty()).map(str::to_owned)
}

impl Uses {
    fn outside(&self, owner: &str, name: &str) -> bool {
        self.library.contains(name)
            || self.by_owner.iter().any(|(other, names)| other != owner && names.contains(name))
    }
}

impl Public<'_> {
    fn add(&mut self, visibility: &Visibility, name: &proc_macro2::Ident) {
        if matches!(visibility, Visibility::Public(_)) {
            self.names.push((name.to_string(), line_of(name)));
        }
    }
}

impl<'ast> Visit<'ast> for Public<'_> {
    fn visit_item(&mut self, item: &'ast Item) {
        match item {
            Item::Const(i) => self.add(&i.vis, &i.ident),
            Item::Enum(i) => self.add(&i.vis, &i.ident),
            Item::Fn(i) => self.add(&i.vis, &i.sig.ident),
            Item::Mod(i) => self.add(&i.vis, &i.ident),
            Item::Static(i) => self.add(&i.vis, &i.ident),
            Item::Struct(i) => self.add(&i.vis, &i.ident),
            Item::Trait(i) => self.add(&i.vis, &i.ident),
            Item::Type(i) => self.add(&i.vis, &i.ident),
            _ => {}
        }
        visit::visit_item(self, item);
    }

    fn visit_impl_item_fn(&mut self, item: &'ast ImplItemFn) {
        self.add(&item.vis, &item.sig.ident);
    }

    fn visit_field(&mut self, field: &'ast Field) {
        if let Some(name) = &field.ident {
            self.add(&field.vis, name);
        }
    }

    fn visit_variant(&mut self, variant: &'ast Variant) {
        if self.source.is_in("compiler") {
            self.variants.push((variant.ident.to_string(), line_of(variant)));
        }
    }
}
