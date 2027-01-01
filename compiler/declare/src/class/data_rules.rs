use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name, StmtKind as Written};

use crate::class::bases::Decl;
use crate::class::data::{Data, word};
use crate::func::funcs::has;
use crate::world::{PROGRAM, World};

const ORDERS: [&str; 4] = ["__lt__", "__le__", "__gt__", "__ge__"];

const NO_HASH: &str = "an object has no hash yet, so it cannot be a dict key or set item";

fn is_flag(exprs: &ast::Exprs, id: ast::ExprId) -> Option<bool> {
    match exprs[id].kind {
        Ast::Literal(Literal::Bool(yes)) => Some(yes),
        _ => None,
    }
}

impl World<'_> {
    fn told_absent(&mut self, of: &Decl) {
        for stmt in &of.decl.body {
            let Written::Annotated { annotation, value, .. } = &stmt.kind else { continue };
            if let Ast::Subscript(head, _) = &of.exprs[*annotation].kind {
                self.absent_name(*head);
            }
            if let Some(Ast::Call(call)) = value.map(|value| &of.exprs[value].kind) {
                self.absent_name(call.callee);
            }
        }
    }

    pub(crate) fn data_rules(&mut self, of: &Decl) {
        self.told_absent(of);
        if self.is_keyed(of.at) {
            return;
        }
        let is_record = has(of.exprs, &of.decl.bases, "NamedTuple");
        if of.is_data() {
            self.option_rules(of);
            self.told_frozen(of);
            self.told_orderings(of);
        }
        if of.is_data() || is_record {
            self.told_defaults(of, is_record);
        } else {
            self.told_unfilled(of);
        }
    }

    fn refuse(&mut self, span: Span, text: String) {
        self.error(Code::InvalidClassDefinition, span, text);
    }

    fn option_rules(&mut self, of: &Decl) {
        let call = of.decl.decorators.iter().find_map(|id| match &of.exprs[*id].kind {
            Ast::Call(call) if has(of.exprs, &[call.callee], "dataclass") => Some(call),
            _ => None,
        });
        let Some(call) = call else { return };
        if let Some(first) = call.args.first() {
            let text = "`@dataclass(...)` takes keyword options only";
            return self.refuse(of.exprs[*first].span, text.to_owned());
        }
        for given in &call.keywords {
            let name = given.name.as_deref().unwrap_or("**");
            let value = of.exprs[given.value].span;
            let whole = Span { start: value.start.saturating_sub(self.word_before(value)), ..value };
            let flag = is_flag(of.exprs, given.value);
            let refused = match name {
                "unsafe_hash" => Some((whole, format!("`@dataclass({name}=...)`: {NO_HASH}"))),
                "weakref_slot" => {
                    Some((whole, format!("`@dataclass({name}=...)`: an object has no weak reference")))
                }
                "frozen" | "kw_only" | "slots" | "order" | "eq" | "repr" | "init" | "match_args"
                    if flag.is_none() =>
                {
                    Some((value, format!("`{name}=` is `True` or `False`")))
                }
                "repr" | "init" | "match_args" if flag == Some(false) => {
                    Some((whole, format!("`@dataclass({name}=False)` is not supported")))
                }
                "frozen" | "kw_only" | "slots" | "order" | "eq" | "repr" | "init" | "match_args" => None,
                _ => Some((whole, format!("`@dataclass({name}=...)` is not an option it supports"))),
            };
            if let Some((span, text)) = refused {
                return self.refuse(span, text);
            }
        }
    }

    fn word_before(&self, value: Span) -> u32 {
        let before = self.input.sources.text(Span { start: 0, end: value.start, ..value });
        let head = before.trim_end().strip_suffix('=').unwrap_or(before).trim_end();
        let name = head.chars().rev().take_while(|c| c.is_alphanumeric() || *c == '_').count();
        types::syntax::diagnostics::small(before.len() - head.len() + name)
    }

    fn told_frozen(&mut self, of: &Decl) {
        let mine = Data::of(of.exprs, of.decl).is_some_and(|data| data.is_frozen);
        for base in &of.decl.bases {
            let Some(above) =
                self.class_decl(0, *base).filter(|at| *at < self.classes_of(PROGRAM) && *at != of.at)
            else {
                continue;
            };
            let base = self.class_decls[above].decl;
            let theirs = Data::of(of.exprs, base).filter(|data| !data.is_record).map(|data| data.is_frozen);
            if theirs.is_none_or(|theirs| theirs == mine) {
                continue;
            }
            let kind = if mine {
                "a frozen dataclass from a non-frozen one"
            } else {
                "a non-frozen dataclass from a frozen one"
            };
            let text = format!("cannot inherit {kind}, as CPython refuses");
            let help = format!("give `{}` and `{}` the same `frozen=`", of.decl.name, base.name);
            let span = of.decl.decorators.first().map_or(of.header, |id| of.exprs[*id].span);
            return self.error_with(Code::InvalidClassDefinition, span, text, Fix::help(help));
        }
    }

    fn told_orderings(&mut self, of: &Decl) {
        let is_ordered = Data::of(of.exprs, of.decl).is_some_and(|data| data.orders);
        let clash = ORDERS.iter().filter(|_| is_ordered).find_map(|name| of.method(name));
        if let Some((method, span)) = clash {
            let why = "and CPython raises TypeError if the class defines it";
            self.refuse(span, format!("`@dataclass(order=True)` writes `{}`, {why}", method.name));
        }
    }

    fn defaults_above(&self, of: &Decl) -> Option<Name> {
        let above = self.lineage(of.at).into_iter().skip(1).filter(|at| self.class_decls[*at].in_program());
        let mut found = above.filter_map(|at| {
            let base = Decl { at, decl: self.class_decls[at].decl, exprs: of.exprs, header: of.header };
            let all = Data::of(base.exprs, base.decl).is_some_and(|data| data.by_name);
            let fields = base.decl.body.iter().filter_map(|stmt| Self::named_field(&base, stmt));
            let mut given = fields.filter(|(_, annotation, value)| {
                base.is_data()
                    && !self.is_class_var(*annotation)
                    && !self.is_by_name(&base, *value, all)
                    && self.has_default(&base, *value)
            });
            given.next_back().map(|(name, ..)| name.clone())
        });
        found.next_back()
    }

    fn told_defaults(&mut self, of: &Decl, is_record: bool) {
        let mut earlier = self.defaults_above(of);
        let all_named = Data::of(of.exprs, of.decl).is_some_and(|data| data.by_name);
        let is_marker =
            |stmt: &&ast::Stmt| Self::named_field(of, stmt).is_none_or(|(name, ..)| &**name != "_");
        for stmt in of.decl.body.iter().take_while(is_marker) {
            let Some((name, annotation, value)) = Self::named_field(of, stmt) else { continue };
            if self.is_class_var(annotation) || (!is_record && self.is_by_name(of, value, all_named)) {
                continue;
            }
            if self.has_default(of, value) {
                earlier = Some(name.clone());
                continue;
            }
            let Some(earlier) = &earlier else { continue };
            if self
                .lineage(of.at)
                .iter()
                .skip(1)
                .any(|at| Self::declares(self.class_decls[*at].decl, of.exprs, name))
            {
                continue;
            }
            let text = if is_record {
                format!(
                    "field `{name}` without a default follows `{earlier}`, which has one, as CPython rejects"
                )
            } else {
                format!("field `{name}` needs a default because an earlier field has one, as in CPython")
            };
            return self.refuse(stmt.span, text);
        }
    }

    fn declares(decl: &ast::Class, exprs: &ast::Exprs, name: &Name) -> bool {
        decl.body.iter().any(|stmt| match &stmt.kind {
            Written::Annotated { target, .. } => {
                matches!(&exprs[*target].kind, Ast::Name(known) if known == name)
            }
            _ => false,
        })
    }

    fn named_field<'b>(
        of: &Decl<'b>,
        stmt: &ast::Stmt,
    ) -> Option<(&'b Name, ast::ExprId, Option<ast::ExprId>)> {
        let Written::Annotated { target, annotation, value } = &stmt.kind else {
            return None;
        };
        match &of.exprs[*target].kind {
            Ast::Name(name) => Some((name, *annotation, *value)),
            _ => None,
        }
    }

    fn is_class_var(&self, annotation: ast::ExprId) -> bool {
        let text = self.text(0, annotation);
        text.starts_with("ClassVar") || text.starts_with("typing.ClassVar")
    }

    fn field_call<'b>(of: &Decl<'b>, value: Option<ast::ExprId>) -> Option<&'b ast::Call> {
        match &of.exprs[value?].kind {
            Ast::Call(call) if has(of.exprs, &[call.callee], "field") => Some(call),
            _ => None,
        }
    }

    fn is_by_name(&self, of: &Decl, value: Option<ast::ExprId>, all: bool) -> bool {
        let written = Self::field_call(of, value);
        let is = |name: &str| written.and_then(|call| word(call, name)).and_then(|id| is_flag(of.exprs, id));
        is("kw_only").unwrap_or(all) || is("init") == Some(false)
    }

    fn has_default(&self, of: &Decl, value: Option<ast::ExprId>) -> bool {
        match Self::field_call(of, value) {
            Some(call) => word(call, "default").or(word(call, "default_factory")).is_some(),
            None => value.is_some(),
        }
    }

    fn told_unfilled(&mut self, of: &Decl) {
        let is_plain = of.decl.bases.is_empty() && of.decl.decorators.is_empty();
        if !is_plain || self.is_protocol(of.at) || of.method("__init__").is_some() {
            return;
        }
        let has_field = of.decl.body.iter().any(|stmt| match &stmt.kind {
            Written::Annotated { annotation, value: None, .. } => !self.is_class_var(*annotation),
            _ => false,
        });
        if has_field {
            let text =
                "a class with fields needs `@dataclass` or an `__init__` method, either of which fills them";
            self.refuse(of.header, text.to_owned());
        }
    }
}
