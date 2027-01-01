use types::syntax::diagnostics::{Code, Edit, Fix, Span};
use types::syntax::{self as ast, ExprKind, StmtKind};

use crate::class::bases::Decl;
use crate::class::unset::{each_inside, part_of, stores};
use crate::func::funcs::has;
use crate::world::{PROGRAM, World};

const KNOWN: [&str; 14] = [
    "__init__",
    "__setitem__",
    "__call__",
    "__round__",
    "__reduce__",
    "__replace__",
    "__enter__",
    "__aenter__",
    "__exit__",
    "__aexit__",
    "__post_init__",
    "__aiter__",
    "__anext__",
    "__match_args__",
];

const UNUSED: [&str; 6] =
    ["__getstate__", "__setstate__", "__reduce_ex__", "__getnewargs__", "__dir__", "__sizeof__"];

fn advice(name: &str) -> String {
    let core = name.trim_matches('_');
    let text = match core {
        "hash" => {
            "leave it out, and use a tuple of the fields that tell two objects apart as the dict key or set item"
        }
        "missing" => "use `collections.defaultdict`, or test `key in d` before the read",
        "index" => "write `__int__`, and call `int(x)` where a number is needed",
        "await" => "write an `async def` method, and await its call",
        "fspath" => "write a method that gives the path as a `str`, and pass its call",
        "new" => "set the fields in `__init__`, or write a `@classmethod` that builds the object",
        "class_getitem" => "derive the class from `Generic[T]`",
        "init_subclass" => "write a function, and call it once for each subclass",
        _ if name.ends_with("copy__") => "leave it out: `copy.deepcopy` copies every field of an object",
        "getattr" | "getattribute" => {
            "give each field a name in `__init__`, or keep a `dict` in a field and read it with a method"
        }
        "setattr" | "delattr" => "write a method, or a `@property` with a setter, for the field it watches",
        "get" | "set" | "delete" | "set_name" => "write a `@property` in each class that has the field",
        "getstate" | "setstate" | "reduce_ex" | "getnewargs" => {
            "leave it out: typethon does not pickle objects"
        }
        "dir" | "sizeof" => "leave it out: no function of typethon calls it",
        "lshift" | "rshift" | "rlshift" | "rrshift" => {
            "give it a name, such as `shifted`, and call it where the operator stands"
        }
        _ => {
            return format!("give it a name without underscores, such as `{core}`, and call it by that name");
        }
    };
    text.to_owned()
}

impl World<'_> {
    pub(super) fn told_refused(&mut self, of: &Decl, method: &ast::Function, span: Span) -> bool {
        let name = &*method.name;
        let is_special = name.len() > 4 && name.starts_with("__") && name.ends_with("__");
        let core = name.trim_matches('_');
        let is_refused = ["hash", "lshift", "rshift", "rlshift", "rrshift"].contains(&core);
        if !is_special
            || (!is_refused && (KNOWN.contains(&name) || crate::class::method_rules::wanted(name).is_some()))
        {
            return false;
        }
        let is_gone = UNUSED.contains(&name) && of.decl.body.len() > 1 && !self.is_mentioned(name);
        let fix = if is_gone {
            let end = method.body.last().map_or(span, |last| last.span);
            let start = method.decorators.first().map_or(span, |id| of.exprs[*id].span);
            let whole = self.input.sources.whole_lines(start.to(end));
            Fix::unsafe_one(advice(name), vec![Edit { span: whole, text: String::new() }])
        } else {
            Fix::help(advice(name))
        };
        let text = format!("special method `{name}` is not supported");
        self.error_with(Code::UnsupportedSyntax, span, text, fix);
        true
    }

    fn is_mentioned(&self, wanted: &str) -> bool {
        let module = self.units[PROGRAM].module;
        let mut found = false;
        each_inside(&module.body, &mut |stmt| {
            crate::read::flow::parts(stmt).into_iter().for_each(|id| {
                crate::read::flow::walk(&module.exprs, id, &mut |one| {
                    found |=
                        matches!(&module.exprs[one].kind, ExprKind::Attribute(_, name) if **name == *wanted);
                });
            });
        });
        found
    }

    pub(super) fn told_start(&mut self, of: &Decl) {
        let Some((init, span)) = of.method("__init__") else { return };
        if let Some(first) = init.decorators.first() {
            let text = "`__init__` takes no decorator";
            self.error(Code::InvalidClassDefinition, of.exprs[*first].span, text.to_owned());
            return;
        }
        let none = init.result.filter(|id| self.input.sources.text(of.exprs[*id].span) != "None");
        if let Some(result) = none {
            let text = "`__init__` returns None, as CPython requires".to_owned();
            return self.error(Code::InvalidReturnType, of.exprs[result].span, text);
        }
        if init.is_async {
            let text = "`__init__` cannot be `async`: it builds its object before anything can wait";
            return self.error(Code::InvalidAsync, span, text.to_owned());
        }
        if of.is_data() {
            self.told_undeclared(of, init);
        }
    }

    fn told_undeclared(&mut self, of: &Decl, init: &ast::Function) {
        let Some(own) = init.params.first().map(|param| &param.name) else { return };
        let mut known = Vec::new();
        for at in self.lineage(of.at) {
            let home = &self.class_decls[at];
            let exprs = &self.units[home.unit].module.exprs;
            known.extend(home.decl.body.iter().filter_map(|stmt| match &stmt.kind {
                StmtKind::Annotated { target, .. } => exprs[*target].name().cloned(),
                StmtKind::Function(one) if has(exprs, &one.decorators, "setter") => Some(one.name.clone()),
                _ => None,
            }));
        }
        let mut set = stores(of.exprs, &init.body);
        set.retain(|(id, name)| part_of(of.exprs, *id, own).is_some() && !known.contains(name));
        let Some((at, name)) = set.into_iter().min_by_key(|(id, _)| of.exprs[*id].span.start) else {
            return;
        };
        let text = format!("field `self.{name}` of a dataclass needs an annotation in the class body");
        let help = "the repr and `==` that `@dataclass` writes read only the annotated fields";
        self.error_with(Code::InvalidClassDefinition, of.exprs[at].span, text, Fix::help(help));
    }

    pub(super) fn told_slots(&mut self, of: &Decl) {
        let listed = of.decl.body.iter().find_map(|stmt| match &stmt.kind {
            StmtKind::Assign(all, value) if all.len() == 1 => {
                let is_it = of.exprs[all[0]].name().is_some_and(|name| **name == *"__slots__");
                is_it.then_some((stmt, *value))
            }
            _ => None,
        });
        let Some((stmt, value)) = listed else { return };
        let all = match &of.exprs[value].kind {
            ExprKind::Tuple(all) | ExprKind::List(all) => all.clone(),
            _ => vec![value],
        };
        let texts: Option<Vec<String>> = all
            .iter()
            .map(|id| match &of.exprs[*id].kind {
                ExprKind::Literal(ast::Literal::Str(text)) => Some(text.to_string()),
                _ => None,
            })
            .collect();
        let Some(names) = texts else {
            let text = "`__slots__` lists the attribute names as strings, as in `__slots__ = (\"x\", \"y\")`";
            return self.error(Code::InvalidClassDefinition, stmt.span, text.to_owned());
        };
        if !of.decl.bases.is_empty() {
            return;
        }
        let missing = self.stored_by(of.at).into_iter().find(|name| !names.iter().any(|one| **one == **name));
        if let Some(name) = missing {
            let own = &of.decl.name;
            let why = "is not in `__slots__`, where CPython raises AttributeError";
            let text = format!("`{name}` is set on a `{own}` but {why}");
            let help = Fix::help(format!("add \"{name}\" to `__slots__`"));
            self.error_with(Code::InvalidClassDefinition, stmt.span, text, help);
        }
    }
}
