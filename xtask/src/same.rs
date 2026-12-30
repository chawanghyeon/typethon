use std::collections::{BTreeMap, HashMap, HashSet};
use std::ops::Range;

use syn::spanned::Spanned;
use syn::visit::{self, Visit};
use syn::{Block, Expr, ImplItemFn, ItemFn, PatIdent};

use crate::limits::Limits;
use crate::tokens::{Kind, Token};
use crate::workspace::{Problem, Source, Workspace};

struct Fragment<'a> {
    source: &'a Source,
    bytes: Range<usize>,
    line: usize,
}

struct Fragments<'a, 'b> {
    source: &'a Source,
    least: usize,
    locals: HashSet<String>,
    found: &'b mut BTreeMap<u128, Vec<Fragment<'a>>>,
}

struct Locals(HashSet<String>);

impl<'ast> Visit<'ast> for Locals {
    fn visit_pat_ident(&mut self, name: &'ast PatIdent) {
        self.0.insert(name.ident.to_string());
        visit::visit_pat_ident(self, name);
    }
}

pub(crate) fn problems(space: &Workspace, limits: &Limits) -> Vec<Problem> {
    let mut found = BTreeMap::new();
    for source in &space.sources {
        let mut fragments = Fragments {
            source,
            least: limits.count("same", "tokens"),
            locals: HashSet::new(),
            found: &mut found,
        };
        fragments.visit_file(&source.tree);
    }
    let mut pairs: Vec<_> = found.values().filter_map(|all| pair(all)).collect();
    pairs.sort_by_key(|(a, _)| std::cmp::Reverse(a.bytes.len()));
    largest(&pairs)
}

fn pair<'a>(all: &'a [Fragment<'a>]) -> Option<(&'a Fragment<'a>, &'a Fragment<'a>)> {
    let first = all.first()?;
    let second = all.iter().find(|other| !overlap(first, other))?;
    Some((first, second))
}

fn overlap(a: &Fragment, b: &Fragment) -> bool {
    a.source.path == b.source.path && a.bytes.start < b.bytes.end && b.bytes.start < a.bytes.end
}

fn largest(pairs: &[(&Fragment, &Fragment)]) -> Vec<Problem> {
    let mut told: Vec<&Fragment> = Vec::new();
    let mut found = Vec::new();
    for (first, second) in pairs {
        if told.iter().any(|t| overlap(t, first) || overlap(t, second)) {
            continue;
        }
        told.extend([first, second]);
        let text = format!("the same code stands at {}:{}", second.source.path, second.line);
        found.push(Problem::new(&first.source.path, first.line, "same-code", text));
    }
    found
}

impl Fragments<'_, '_> {
    fn function(&mut self, tree: impl Fn(&mut Locals), body: &Block) {
        let mut locals = Locals(HashSet::new());
        tree(&mut locals);
        let outer = std::mem::replace(&mut self.locals, locals.0);
        self.visit_block(body);
        self.locals = outer;
    }

    fn add(&mut self, bytes: Range<usize>) {
        let tokens = self.source.tokens.within(&bytes);
        if tokens.len() < self.least {
            return;
        }
        let key = self.key(tokens);
        let line = tokens.first().map_or(0, |t| t.line);
        self.found.entry(key).or_default().push(Fragment { source: self.source, bytes, line });
    }

    fn key(&self, tokens: &[Token]) -> u128 {
        let mut order: HashMap<&str, usize> = HashMap::new();
        let mut text = String::new();
        for token in tokens {
            if token.kind == Kind::Name && self.locals.contains(&token.text) {
                let next = order.len();
                let number = *order.entry(&token.text).or_insert(next);
                text.push_str(&format!("${number}"));
            } else {
                text.push_str(&token.text);
            }
            text.push('\u{1}');
        }
        xxhash_rust::xxh3::xxh3_128(text.as_bytes())
    }
}

impl<'ast> Visit<'ast> for Fragments<'_, '_> {
    fn visit_item_fn(&mut self, item: &'ast ItemFn) {
        self.function(|locals| locals.visit_item_fn(item), &item.block);
    }

    fn visit_impl_item_fn(&mut self, item: &'ast ImplItemFn) {
        self.function(|locals| locals.visit_impl_item_fn(item), &item.block);
    }

    fn visit_block(&mut self, block: &'ast Block) {
        let spans: Vec<_> = block.stmts.iter().map(|s| s.span().byte_range()).collect();
        for (i, first) in spans.iter().enumerate() {
            for last in spans.iter().skip(i) {
                self.add(first.start..last.end);
            }
        }
        visit::visit_block(self, block);
    }

    fn visit_expr(&mut self, expr: &'ast Expr) {
        if !matches!(expr, Expr::Block(_)) {
            self.add(expr.span().byte_range());
        }
        visit::visit_expr(self, expr);
    }
}
