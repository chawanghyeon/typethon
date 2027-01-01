use types::syntax::diagnostics::{Code, Edit, Fix, Span, small};
use types::syntax::{self as ast, ExprKind as Ast, Passing, StmtKind as Written};

use crate::class::bases::Decl;
use crate::func::funcs::has;
use crate::world::{PROGRAM, World};

const ALONE: [&str; 22] = [
    "str", "repr", "len", "bool", "iter", "reversed", "next", "neg", "pos", "invert", "abs", "int", "bytes",
    "float", "floor", "ceil", "trunc", "del", "aiter", "anext", "enter", "aenter",
];

const PAIRED: [&str; 24] = [
    "format", "eq", "ne", "lt", "le", "gt", "ge", "contains", "getitem", "delitem", "add", "sub", "mul",
    "and", "or", "xor", "truediv", "floordiv", "mod", "pow", "matmul", "divmod", "lshift", "rshift",
];

pub fn is_update(name: &str) -> bool {
    let core = name.strip_prefix("__i").and_then(|rest| rest.strip_suffix("__"));
    core.is_some_and(|core| PAIRED[10..].contains(&core))
}

pub fn wanted(name: &str) -> Option<usize> {
    let core = name.strip_prefix("__")?.strip_suffix("__")?;
    let turned = |sign: char| core.strip_prefix(sign).is_some_and(|rest| PAIRED[10..].contains(&rest));
    if ALONE.contains(&core) {
        return Some(0);
    }
    (PAIRED.contains(&core) || turned('r') || turned('i')).then_some(1)
}

const REASONS: [(&str, &str); 9] = [
    ("__new__", "would build the members by hand"),
    ("_missing_", "would change what a lookup of an unknown value gives"),
    ("_generate_next_value_", "would change the numbers `auto()` gives"),
    ("_ignore_", "would take names out of the members"),
    ("__repr__", "would change how a member is shown in a list"),
    ("__eq__", "would change how members compare"),
    ("__hash__", "would change how members are keys"),
    ("__bool__", "would change the truth of a member"),
    ("__format__", "would change how an f-string shows a member"),
];

impl World<'_> {
    pub(crate) fn method_rules(&mut self, of: &Decl) {
        let is_members = self.is_members(of.at);
        for (method, span) in of.methods() {
            let span = self.past_decorators(&method.decorators, span);
            let is_told = is_members && self.told_member(of, method, span);
            let is_told = is_told || self.told_refused(of, method, span);
            if !is_told {
                self.told_params(method, span);
                self.told_field(of, method, span);
            }
        }
        self.told_built(of);
        self.told_pair(of);
        self.told_abstract(of);
    }

    fn rule(&mut self, span: Span, text: String, help: Option<String>) {
        match help {
            Some(help) => self.error_with(Code::InvalidClassDefinition, span, text, Fix::help(help)),
            None => self.error(Code::InvalidClassDefinition, span, text),
        }
    }

    fn told_member(&mut self, of: &Decl, method: &ast::Function, span: Span) -> bool {
        let (name, own) = (&method.name, &of.decl.name);
        if let Some((_, why)) = REASONS.iter().find(|(refused, _)| **refused == **name) {
            let text = format!("`{name}` {why}, so an enum does not take it");
            self.rule(span, text, Some(format!("remove it from `{own}`")));
            return true;
        }
        if &**name == "__init__" {
            self.told_filled(of, method, span);
            return true;
        }
        let is_taken = of.decl.body.iter().any(|stmt| match &stmt.kind {
            Written::Assign(targets, _) => {
                targets.iter().any(|id| matches!(&of.exprs[*id].kind, Ast::Name(known) if known == name))
            }
            _ => false,
        });
        if is_taken || matches!(&**name, "name" | "value") {
            self.error(Code::NameConflict, span, format!("`{own}` already has a member or method `{name}`"));
        }
        is_taken
    }

    fn told_params(&mut self, method: &ast::Function, span: Span) {
        let Some(count) = wanted(&method.name) else { return };
        let is_update = is_update(&method.name);
        let result = method.result.map(|id| &self.units[PROGRAM].module.exprs[id]);
        if let Some(result) =
            result.filter(|result| is_update && self.input.sources.text(result.span) == "None")
        {
            let name = &method.name;
            let text = format!(
                "an augmented assignment gives its variable what `{name}` returns, so it returns `self`"
            );
            let help = Fix::help("write `-> Self` and `return self`");
            return self.error_with(Code::InvalidReturnType, result.span, text, help);
        }
        let is_plain = |param: &&ast::Param| {
            matches!(param.passing, Passing::Position | Passing::Either) && param.default.is_none()
        };
        let given = method.params.iter().filter(is_plain).count();
        if given == count + 1 && method.params.len() == given {
            return;
        }
        let what = if count == 0 { "only `self`" } else { "`self` and one other parameter" };
        self.rule(span, format!("`{}` takes {what}, as CPython calls it", method.name), None);
    }

    fn told_field(&mut self, of: &Decl, method: &ast::Function, span: Span) {
        let is_field = |stmt: &ast::Stmt| match &stmt.kind {
            Written::Annotated { target, .. } => {
                matches!(&of.exprs[*target].kind, Ast::Name(name) if *name == method.name)
            }
            _ => false,
        };
        if has(of.exprs, &method.decorators, "property") && of.decl.body.iter().any(is_field) {
            let text = format!("property `{}` is also a field of `{}`", method.name, of.decl.name);
            self.error_with(Code::NameConflict, span, text, Fix::help("rename one"));
        }
    }

    pub(super) fn told_init(&mut self, of: &Decl) {
        let is_plain = of.decl.bases.is_empty() && of.decl.decorators.is_empty();
        if !is_plain || of.method("__init__").is_some() {
            return;
        }
        let is_near =
            |name: &str| name.starts_with('_') && name.ends_with('_') && name.trim_matches('_') == "init";
        let Some((method, span)) = of.methods().find(|(method, _)| is_near(&method.name)) else { return };
        let (name, own) = (&method.name, &of.decl.name);
        let start = span.start + small("def ".len());
        let edit = Edit {
            span: Span { start, end: start + small(name.len()), ..span },
            text: "__init__".to_owned(),
        };
        let why = "Python calls `__init__` to fill the fields of a new object, and";
        let text = format!("{why} `{own}` has only `{name}`");
        let fix = Fix::unsafe_one("name it `__init__`", vec![edit]);
        self.error_with(Code::InvalidClassDefinition, span, text, fix);
    }

    fn told_built(&mut self, of: &Decl) {
        let init = of.method("__init__");
        let is_frozen = crate::class::data::Data::of(of.exprs, of.decl).is_some_and(|data| data.is_frozen);
        if let (Some((_, span)), true) = (init, is_frozen && of.is_data()) {
            let text = "a frozen dataclass has no `__init__` of its own, as CPython's frozen `__setattr__` refuses \
                        its fields";
            self.rule(
                span,
                text.to_owned(),
                Some("remove `__init__` and let `@dataclass` write it".to_owned()),
            );
        }
        let Some((after, span)) = of.method("__post_init__") else { return };
        if !of.is_data() || init.is_some() {
            let text = "`__post_init__` runs at the end of the `__init__` that `@dataclass` writes";
            let help = "add `@dataclass` and remove `__init__`, or call the method from `__init__`";
            self.rule(span, text.to_owned(), Some(help.to_owned()));
        } else if after.params.len() > 1 {
            self.rule(span, "`__post_init__` takes only `self`".to_owned(), None);
        }
    }

    fn told_pair(&mut self, of: &Decl) {
        for [first, last] in [["__enter__", "__exit__"], ["__aenter__", "__aexit__"]] {
            let has = |name: &str| {
                self.lineage(of.at).iter().any(|at| self.class_decls[*at].method(name).is_some())
            };
            let alone = match (of.method(first), of.method(last)) {
                (Some(one), None) if !has(last) => Some(one),
                (None, Some(one)) if !has(first) => Some(one),
                _ => None,
            };
            if let Some((_, span)) = alone.filter(|_| !self.is_protocol(of.at)) {
                let text = format!("`{}` defines `{first}` or `{last}` without the other", of.decl.name);
                self.rule(span, text, None);
            }
        }
    }

    fn told_abstract(&mut self, of: &Decl) {
        if !of.decl.bases.is_empty() || !of.decl.keywords.is_empty() {
            return;
        }
        let found = of.methods().find(|(method, _)| has(of.exprs, &method.decorators, "abstractmethod"));
        if let Some((method, span)) = found {
            let span = self.past_decorators(&method.decorators, span);
            let text = "`@abstractmethod` is enforced only in a class based on `ABC`";
            self.rule(span, text.to_owned(), Some("add `ABC` to the bases of this class".to_owned()));
        }
    }
}
