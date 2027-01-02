use types::Type;
use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Name, StmtKind as Written};

use crate::func::funcs::has;
use crate::world::{PROGRAM, World};
use resolve::Bound;

pub(crate) struct Decl<'a> {
    pub at: usize,
    pub decl: &'a ast::Class,
    pub exprs: &'a ast::Exprs,
    pub(crate) header: Span,
}

impl<'a> Decl<'a> {
    pub(super) fn is_data(&self) -> bool {
        has(self.exprs, &self.decl.decorators, "dataclass")
    }

    pub(crate) fn method(&self, name: &str) -> Option<(&'a ast::Function, Span)> {
        self.methods().find(|(method, _)| *method.name == *name)
    }

    pub(crate) fn methods(&self) -> impl Iterator<Item = (&'a ast::Function, Span)> + use<'a> {
        self.decl.body.iter().filter_map(|stmt| match &stmt.kind {
            Written::Function(function) => Some((function, stmt.span)),
            _ => None,
        })
    }
}

const HELD: &str = "with a method for each thing the program does with it";

fn base_help(name: &str) -> Option<String> {
    let wide = match name {
        "tuple" => return Some("extend `NamedTuple` and write the items as fields".to_owned()),
        "type" => {
            let text =
                "a class made by a metaclass is written out, or made by a function that returns an object";
            return Some(text.to_owned());
        }
        "str" | "bytes" | "int" | "float" | "bool" | "complex" => {
            let kept = "in a field of a `@dataclass(frozen=True)`, or give it a name with `NewType`";
            return Some(format!("keep the `{name}` {kept}"));
        }
        "dict" => "MutableMapping[K, V]",
        "list" => "MutableSequence[T]",
        "set" => "MutableSet[T]",
        "frozenset" => "Set[T]",
        _ => return None,
    };
    let other = format!("or extend `{wide}` of `collections.abc`, which writes most of them");
    Some(format!("keep a `{name}` in a field, {HELD}, {other}"))
}

pub fn is_builtin(name: &str) -> bool {
    base_help(name).is_some()
}

fn merged(orders: Vec<Vec<usize>>) -> Option<Vec<usize>> {
    let mut left: Vec<Vec<usize>> = orders.into_iter().filter(|order| !order.is_empty()).collect();
    let mut found = Vec::new();
    while !left.is_empty() {
        let is_free = |at: &usize| left.iter().all(|order| !order.iter().skip(1).any(|one| one == at));
        let next = left.iter().filter_map(|order| order.first()).copied().find(is_free)?;
        found.push(next);
        left.iter_mut().for_each(|order| order.retain(|one| *one != next));
        left.retain(|order| !order.is_empty());
    }
    Some(found)
}

impl<'a> World<'a> {
    pub(crate) fn class_rules(&mut self) {
        for at in 0..self.classes_of(PROGRAM) {
            let (decl, span) = self.units[PROGRAM].found.classes[at];
            let exprs = &self.units[PROGRAM].module.exprs;
            let header = self.past_decorators(&decl.decorators, span);
            let known = self.errors.len();
            let of = Decl { at, decl, exprs, header };
            self.base_rules(&of);
            self.data_rules(&of);
            self.method_rules(&of);
            self.told_start(&of);
            self.told_slots(&of);
            self.told_conflicts(&of);
            if self.errors.len() > known {
                self.refused.insert(at);
            }
            self.told_pairs(&of);
            self.told_init(&of);
            self.told_body_values(&of);
            self.told_base_part(&of);
        }
    }

    pub(crate) fn past_decorators(&self, decorators: &[ast::ExprId], span: Span) -> Span {
        let Some(last) = decorators.last() else {
            return span;
        };
        let end = self.units[PROGRAM].module.exprs[*last].span.end;
        let text = self.input.sources.text(Span { start: end, ..span });
        let line = text.split_inclusive('\n').scan(0, |at, line| {
            let start = *at;
            *at += line.len();
            Some((start, line))
        });
        let is_code = |line: &str| !matches!(line.trim_start().chars().next(), None | Some('#'));
        let found = line.skip(1).find(|(_, line)| is_code(line));
        found.map_or(span, |(at, line)| {
            let indent = line.len() - line.trim_start().len();
            Span { start: end + types::syntax::diagnostics::small(at + indent), ..span }
        })
    }

    fn base_rules(&mut self, of: &Decl) {
        if let Some(given) = of.decl.keywords.first()
            && !self.is_keyed(of.at)
        {
            let word = given.name.as_deref().unwrap_or("**");
            let (text, help) = if word == "metaclass" {
                let help =
                    "write what it does as a function that takes the object, or as a method of a base class";
                ("typethon has no metaclasses".to_owned(), help.to_owned())
            } else {
                let help = format!("take `{word}=` out, and give the value as a constant of the class");
                (format!("`class {}` takes base classes only", of.decl.name), help)
            };
            self.error_with(Code::InvalidClassDefinition, of.exprs[given.value].span, text, Fix::help(help));
        }
        for at in 0..of.decl.bases.len() {
            self.base_rule(of, at);
        }
        self.told_order(of);
    }

    fn base_rule(&mut self, of: &Decl, at: usize) {
        let base = of.decl.bases[at];
        let named = match &of.exprs[base].kind {
            Ast::Subscript(named, _) => *named,
            _ => base,
        };
        let span = of.exprs[base].span;
        let Ast::Name(name) = &of.exprs[named].kind else {
            let text = "a class extends another class by its name";
            let help = Fix::help("give the class it extends a `class` statement or an import of its own");
            return self.error_with(Code::InvalidClassDefinition, span, text, help);
        };
        if self.told_alias(name, span) {
            return;
        }
        let is_import = self.special(0, name).is_some();
        if self.stands_above(name, of) || is_import || self.absent_name(named) {
            return;
        }
        let is_stood = self.is_members(of.at) && Type::named(name).is_some();
        if is_stood {
            return;
        }
        if let (Some(help), true) = (base_help(name), self.units[PROGRAM].found.bound(name).is_none()) {
            let text =
                format!("a class cannot extend `{name}`, a builtin type whose methods are compiled in place");
            return self.error_with(Code::InvalidClassDefinition, span, text, Fix::help(help));
        }
        let text = self.unknown_base(of, name);
        self.error(Code::InvalidClassDefinition, span, text);
    }

    fn told_alias(&mut self, name: &Name, span: Span) -> bool {
        let Some((unit, Bound::Alias(written))) = self.bound(PROGRAM, name) else {
            return false;
        };
        if unit == PROGRAM || self.class_named(PROGRAM, name).is_some() {
            return false;
        }
        let written = self.text(unit, written);
        let text = format!("a class extends one class, and `{name}` stands for `{written}` here");
        let help = Fix::help("use one of these classes, or write a function that gives the value");
        self.error_with(Code::InvalidClassDefinition, span, text, help);
        true
    }

    fn unknown_base(&self, of: &Decl, name: &Name) -> String {
        let own = &of.decl.name;
        if of.decl.bases.len() == 1 {
            return format!("`{name}` is neither a class defined above `{own}` nor an exception of typethon");
        }
        if self.is_error_class(of.at) {
            return format!(
                "`{name}` is no exception defined above `{own}`, and every base of one is an exception"
            );
        }
        format!(
            "`{name}` is not a plain class defined above `{own}`; a class with several bases extends classes of \
             the program, none of them generic"
        )
    }

    fn stands_above(&self, name: &Name, of: &Decl) -> bool {
        let class = self.class_named(0, name);
        let known = |at: usize| {
            at >= self.classes_of(PROGRAM) || self.units[PROGRAM].found.classes[at].1.start < of.header.start
        };
        &**name == "object"
            || class.is_some_and(|at| {
                known(at) && at != of.at && (at < self.classes_of(PROGRAM) || self.is_error_class(at))
            })
    }

    fn order_of(&self, decl: usize, deep: usize) -> Option<Vec<usize>> {
        let class = &self.class_decls[decl];
        let bases: Vec<usize> =
            class.decl.bases.iter().filter_map(|base| self.class_decl(class.unit, *base)).collect();
        if deep == 0 || bases.contains(&decl) {
            return Some(vec![decl]);
        }
        let above: Option<Vec<Vec<usize>>> =
            bases.iter().map(|base| self.order_of(*base, deep - 1)).collect();
        let mut orders = above?;
        orders.push(bases);
        let mut found = vec![decl];
        found.extend(merged(orders)?);
        Some(found)
    }

    fn told_order(&mut self, of: &Decl) {
        let deep = self.class_decls.len();
        let bases: Vec<usize> = of
            .decl
            .bases
            .iter()
            .filter_map(|base| self.class_decl(0, *base))
            .filter(|at| *at != of.at)
            .collect();
        let is_right_above = bases.iter().all(|base| self.order_of(*base, deep).is_some());
        if bases.len() < 2 || !is_right_above || self.order_of(of.at, deep).is_some() {
            return;
        }
        let names: Vec<&str> = bases.iter().map(|at| &*self.class_decls[*at].decl.name).collect();
        let text = format!(
            "the bases `{}` of `{}` have no consistent method resolution order, as CPython refuses",
            names.join(", "),
            of.decl.name
        );
        let help = Fix::help("list a class before the classes it extends");
        self.error_with(Code::InvalidClassDefinition, of.header, text, help);
    }
}
