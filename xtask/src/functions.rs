use syn::spanned::Spanned;
use syn::visit::{self, Visit};
use syn::{BinOp, Expr, ExprMatch, ImplItemFn, ItemFn, Local, Pat, Signature, Stmt, TraitItemFn};

use crate::limits::Limits;
use crate::workspace::{Problem, Source};

struct Measured {
    paths: usize,
    statements: usize,
    depth: usize,
    deepest: usize,
}

struct Functions<'a> {
    source: &'a Source,
    limits: &'a Limits,
    problems: Vec<Problem>,
}

pub(crate) fn problems(source: &Source, limits: &Limits) -> Vec<Problem> {
    let mut found = Functions { source, limits, problems: Vec::new() };
    let lines = source.text.lines().count();
    let most = limits.count("file", "lines");
    if lines > most {
        found.report(lines, "file-lines", format!("{lines} lines, at most {most}"));
    }
    found.visit_file(&source.tree);
    found.problems
}

impl Functions<'_> {
    fn report(&mut self, line: usize, rule: &'static str, text: String) {
        self.problems.push(Problem::new(&self.source.path, line, rule, text));
    }

    fn check(&mut self, signature: &Signature, body: &syn::Block) {
        let mut measured = Measured { paths: 1, statements: 0, depth: 0, deepest: 0 };
        measured.visit_block(body);
        let counts = [
            ("paths", measured.paths),
            ("statements", measured.statements),
            ("arguments", signature.inputs.len()),
            ("nesting", measured.deepest),
        ];
        for (name, count) in counts {
            let most = self.limits.count("function", name);
            if count > most {
                let text = format!("`{}` has {count} {name}, at most {most}", signature.ident);
                self.report(signature.ident.span().start().line, "function-size", text);
            }
        }
    }
}

impl<'ast> Visit<'ast> for Functions<'_> {
    fn visit_item_fn(&mut self, item: &'ast ItemFn) {
        self.check(&item.sig, &item.block);
        visit::visit_item_fn(self, item);
    }

    fn visit_impl_item_fn(&mut self, item: &'ast ImplItemFn) {
        self.check(&item.sig, &item.block);
        visit::visit_impl_item_fn(self, item);
    }

    fn visit_trait_item_fn(&mut self, item: &'ast TraitItemFn) {
        if let Some(body) = &item.default {
            self.check(&item.sig, body);
        }
        visit::visit_trait_item_fn(self, item);
    }
}

impl Measured {
    fn branches(&mut self, tree: &ExprMatch) {
        let guards = tree.arms.iter().filter(|a| matches!(a.pat, Pat::Guard(_))).count();
        let table = tree.arms.iter().all(|arm| is_one_step(&arm.body));
        let arms = if table { 1 } else { tree.arms.len() - usize::from(!tree.arms.is_empty()) };
        self.paths += guards + arms;
    }

    fn nested(&mut self, expr: &Expr) {
        self.depth += 1;
        self.deepest = self.deepest.max(self.depth);
        visit::visit_expr(self, expr);
        self.depth -= 1;
    }
}

fn is_one_step(expr: &Expr) -> bool {
    match expr {
        Expr::Block(inner) => match inner.block.stmts.as_slice() {
            [] => true,
            [Stmt::Expr(only, _)] => is_one_step(only),
            _ => false,
        },
        Expr::If(_) | Expr::Match(_) | Expr::While(_) | Expr::ForLoop(_) | Expr::Loop(_) => false,
        _ => true,
    }
}

impl<'ast> Visit<'ast> for Measured {
    fn visit_item(&mut self, _: &'ast syn::Item) {}

    fn visit_stmt(&mut self, stmt: &'ast Stmt) {
        self.statements += 1;
        visit::visit_stmt(self, stmt);
    }

    fn visit_local(&mut self, local: &'ast Local) {
        if local.init.as_ref().is_some_and(|i| i.diverge.is_some()) {
            self.paths += 1;
        }
        visit::visit_local(self, local);
    }

    fn visit_expr(&mut self, expr: &'ast Expr) {
        match expr {
            Expr::If(tree) => {
                self.paths += 1;
                self.visit_expr(&tree.cond);
                self.depth += 1;
                self.deepest = self.deepest.max(self.depth);
                self.visit_block(&tree.then_branch);
                self.depth -= 1;
                self.otherwise(tree);
            }
            Expr::While(_) | Expr::ForLoop(_) => {
                self.paths += 1;
                self.nested(expr);
            }
            Expr::Loop(_) => self.nested(expr),
            Expr::Match(tree) => {
                self.branches(tree);
                self.nested(expr);
            }
            Expr::Binary(tree) => {
                self.paths += usize::from(matches!(tree.op, BinOp::And(_) | BinOp::Or(_)));
                visit::visit_expr(self, expr);
            }
            _ => visit::visit_expr(self, expr),
        }
    }
}

impl Measured {
    fn otherwise(&mut self, tree: &syn::ExprIf) {
        let Some((_, rest)) = &tree.else_branch else {
            return;
        };
        if matches!(**rest, Expr::If(_)) {
            self.visit_expr(rest);
        } else {
            self.nested(rest);
        }
    }
}

pub(crate) fn line_of(tree: &impl Spanned) -> usize {
    tree.span().start().line
}
