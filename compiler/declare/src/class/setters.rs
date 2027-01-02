use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, Name, StmtKind as Written};

use crate::func::funcs::has;
use crate::world::{World, in_program};

pub struct ClassDecl<'a> {
    pub unit: usize,
    pub decl: &'a ast::Class,
    pub is_open: bool,
    setters: Vec<usize>,
}

pub const CLASS_PART: &str = "class_part";

impl ClassDecl<'_> {
    pub fn in_program(&self) -> bool {
        in_program(self.unit)
    }
}

pub fn setter(name: &str) -> Name {
    format!("{name}=").into()
}

impl World<'_> {
    pub(crate) fn note_class_parts(&mut self, first: usize) {
        for class in self.class_decls[first..].iter().filter(|class| !class.in_program()) {
            let exprs = &self.units[class.unit].module.exprs;
            self.class_parts.extend(class.decl.body.iter().filter_map(|stmt| match &stmt.kind {
                Written::Function(f) if has(exprs, &f.decorators, CLASS_PART) => Some(f.name.clone()),
                _ => None,
            }));
        }
    }
}

impl<'a> ClassDecl<'a> {
    pub fn new(unit: usize, exprs: &ast::Exprs, decl: &'a ast::Class) -> Self {
        let sets = |(_, stmt): &(usize, &ast::Stmt)| matches!(&stmt.kind, Written::Function(f) if has(exprs, &f.decorators, "setter"));
        let setters = decl.body.iter().enumerate().filter(sets).map(|(at, _)| at).collect();
        Self { unit, decl, is_open: false, setters }
    }

    pub fn method(&self, name: &str) -> Option<(usize, &'a ast::Function, Span)> {
        let (name, sets) = name.strip_suffix('=').map_or((name, false), |name| (name, true));
        self.decl.body.iter().enumerate().find_map(|(at, stmt)| match &stmt.kind {
            Written::Function(f) if *f.name == *name && self.setters.contains(&at) == sets => {
                Some((at, f, stmt.span))
            }
            _ => None,
        })
    }

    pub(crate) fn method_names(&self) -> Vec<Name> {
        let named = |(at, stmt): (usize, &ast::Stmt)| match &stmt.kind {
            Written::Function(f) if self.setters.contains(&at) => Some(setter(&f.name)),
            Written::Function(f) => Some(f.name.clone()),
            _ => None,
        };
        self.decl.body.iter().enumerate().filter_map(named).collect()
    }

    pub(super) fn method_name(&self, at: usize, name: &Name) -> Name {
        if self.setters.contains(&at) { setter(name) } else { name.clone() }
    }
}
