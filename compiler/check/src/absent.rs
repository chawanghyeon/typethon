use types::syntax::diagnostics::{Code, Edit, Fix, Span, large, small};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name, StmtKind as Written};

use types::{ClassId, Copied, Type};

use crate::world::World;

pub(crate) const HOMES: [(&str, &[&str]); 5] = [
    ("dataclasses", &["asdict", "astuple", "dataclass", "field", "fields", "is_dataclass", "replace"]),
    ("typethon", &["borrow", "inout", "own"]),
    ("abc", &["ABC", "abstractmethod"]),
    (
        "typing",
        &[
            "Annotated",
            "Any",
            "ClassVar",
            "Final",
            "Generic",
            "Literal",
            "NamedTuple",
            "Never",
            "NewType",
            "NoReturn",
            "NotRequired",
            "ParamSpec",
            "Protocol",
            "Self",
            "TypeAlias",
            "TypeVar",
            "TypedDict",
            "Union",
            "override",
        ],
    ),
    (
        "collections.abc",
        &["AsyncGenerator", "AsyncIterator", "Awaitable", "Callable", "Generator", "Iterable", "Iterator"],
    ),
];

impl World<'_> {
    pub(crate) fn import_edit(&self, unit: usize, line: &str) -> Option<Edit> {
        let module = &self.units[unit].module;
        if let Some((home, name)) = line.strip_prefix("from ").and_then(|rest| rest.split_once(" import ")) {
            let listed = module.body.iter().find_map(|stmt| match &stmt.kind {
                Written::Import(one) if one.level == 0 && one.from.as_deref() == Some(home) => {
                    one.names.last()
                }
                _ => None,
            });
            if let Some(last) = listed.filter(|last| &*last.name != "*") {
                return Some(Edit { span: last.span.at_end(), text: format!(", {name}") });
            }
        }
        let is_text = |stmt: &ast::Stmt| {
            matches!(&stmt.kind, Written::Expr(id)
                if matches!(module.exprs[*id].kind, Ast::Literal(Literal::Str(_))))
        };
        let first = module.body.iter().find(|stmt| !is_text(stmt))?;
        Some(Edit { span: first.span.at_start(), text: format!("{line}\n") })
    }

    pub(crate) fn copied(&self) -> Copied {
        let is_plain = |class: &ClassId| {
            let info = &self.infos[large(class.0)];
            let decl = &self.class_decls[info.decl];
            decl.unit > 0
                && !self.classes[*class].borrows
                && matches!(&*decl.decl.name, "list" | "dict" | "set")
                && info.args.iter().all(|arg| self.classes.is_shared(arg))
        };
        let is_ending = |one: &Type| {
            let class = one.class().map(|class| &self.class_decls[self.infos[large(class.0)].decl]);
            class.is_some_and(|class| class.unit == 0 && class.method("__del__").is_some())
        };
        let ends = |class: &ClassId| {
            let of = Type::Class(*class, self.classes[*class].name.clone());
            self.classes.reaches(vec![of], is_ending)
        };
        let all = || (0..self.infos.len()).map(|at| ClassId(small(at)));
        let imports = |line: &str| self.import_edit(0, line);
        let home = (self.input.home_of)("deepcopy").unwrap_or_default();
        let is_there = self.units[0].found.bound(&home).is_some();
        Copied {
            plain: all().filter(is_plain).collect(),
            ending: all().filter(ends).collect(),
            import: imports(&format!("import {home}")).filter(|_| !is_there),
            home,
        }
    }

    pub(crate) fn absent_name(&mut self, id: ast::ExprId) -> bool {
        match &self.units[0].module.exprs[id].kind {
            Ast::Name(name) => self.absent(name, self.units[0].module.exprs[id].span),
            _ => false,
        }
    }

    pub(crate) fn absent(&mut self, name: &Name, span: Span) -> bool {
        if span.file > 0 || self.units[0].found.bound(name).is_some() {
            return false;
        }
        let known = HOMES.iter().find(|(_, names)| names.contains(&&**name)).map(|(home, _)| (*home).into());
        let Some(home) = known.or_else(|| (self.input.home_of)(name)) else {
            return false;
        };
        let (span, text, line) = if home == *name {
            let (span, used) = self.read_through(name, span);
            (span, format!("`{used}` is used without `import {name}`"), format!("import {name}"))
        } else {
            (span, format!("`{name}` is used without an import"), format!("from {home} import {name}"))
        };
        let edits = self.import_edit(0, &line).into_iter().collect();
        self.error_with(Code::MissingImport, span, text, Fix::safe(format!("add `{line}`"), edits));
        true
    }

    fn read_through(&self, name: &Name, span: Span) -> (Span, String) {
        let exprs = &self.units[0].module.exprs;
        let whole = exprs.iter().find(|expr| match &expr.kind {
            Ast::Attribute(of, _) => exprs[*of].span == span,
            _ => false,
        });
        whole.map_or_else(
            || (span, name.to_string()),
            |whole| (whole.span, self.input.sources.text(whole.span).to_owned()),
        )
    }

    pub(crate) fn decorator_imports(&mut self) {
        let unit = &self.units[0];
        let classes = unit.found.classes.iter().map(|(class, _)| *class);
        let inside = classes.clone().flat_map(|class| &class.body);
        let functions = unit.module.body.iter().chain(inside).filter_map(|stmt| match &stmt.kind {
            Written::Function(function) => Some(&function.decorators),
            _ => None,
        });
        let all: Vec<ast::ExprId> =
            classes.map(|class| &class.decorators).chain(functions).flatten().copied().collect();
        for id in all {
            let exprs = &self.units[0].module.exprs;
            let named = match &exprs[id].kind {
                Ast::Call(call) => call.callee,
                _ => id,
            };
            self.absent_name(named);
        }
    }
}

pub(crate) fn names_of(module: &str) -> Option<&'static [&'static str]> {
    HOMES.iter().find(|(home, _)| *home == module).map(|(_, names)| *names)
}
