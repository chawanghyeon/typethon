use std::collections::BTreeSet;
use types::Type;
use types::syntax::diagnostics::{Code, Diagnostic, Edit, Fix, Span};
use types::syntax::{self as ast, ExprId, ExprKind, Exprs, Name, Stmt, StmtKind};

use crate::class::bases::Decl;
use crate::class::unset::{is_docstring, is_named, part_of, stores};
use crate::func::funcs::has;
use crate::read::flow::{each_expr, parts, walk};
use crate::world::{PROGRAM, World};

struct Given<'a> {
    stmt: &'a Stmt,
    name: &'a Name,
    annotation: Option<ExprId>,
    value: ExprId,
}

fn given<'a>(exprs: &'a Exprs, body: &'a [Stmt]) -> Vec<Given<'a>> {
    let found = body.iter().filter_map(|stmt| {
        let (target, annotation, value) = match &stmt.kind {
            StmtKind::Assign(all, value) => (all.first().filter(|_| all.len() == 1)?, None, *value),
            StmtKind::Annotated { target, annotation, value: Some(value) } => {
                (target, Some(*annotation), *value)
            }
            _ => return None,
        };
        Some(Given { stmt, name: exprs[*target].name()?, annotation, value })
    });
    found.collect()
}

fn own_stores<'a>(exprs: &'a Exprs, one: &ast::Function) -> BTreeSet<&'a Name> {
    let is_free = ["staticmethod", "classmethod"].iter().any(|how| has(exprs, &one.decorators, how));
    let Some(own) = one.params.first().filter(|_| !is_free) else {
        return BTreeSet::new();
    };
    let found = stores(exprs, &one.body).into_iter();
    found.filter_map(|(id, _)| part_of(exprs, id, &own.name)).collect()
}

fn starts_base(exprs: &Exprs, stmt: &Stmt) -> bool {
    let called = |id: ExprId| match &exprs[id].kind {
        ExprKind::Call(call) => Some(call.callee),
        _ => None,
    };
    let StmtKind::Expr(id) = &stmt.kind else { return false };
    called(*id).is_some_and(|callee| match &exprs[callee].kind {
        ExprKind::Attribute(of, name) => {
            **name == *"__init__" && called(*of).is_some_and(|one| is_named(exprs, one, "super"))
        }
        _ => false,
    })
}

fn set_first<'a>(exprs: &'a Exprs, init: &ast::Function) -> BTreeSet<&'a Name> {
    let Some(own) = init.params.first().map(|param| &param.name) else {
        return BTreeSet::new();
    };
    let mut found = BTreeSet::new();
    for stmt in &init.body {
        let set: Vec<&Name> = match &stmt.kind {
            StmtKind::Assign(all, _) => all.iter().filter_map(|id| part_of(exprs, *id, own)).collect(),
            StmtKind::Annotated { target, .. } => part_of(exprs, *target, own).into_iter().collect(),
            _ => Vec::new(),
        };
        let mut uses = false;
        each_expr(exprs, std::slice::from_ref(stmt), &mut |id| uses |= is_named(exprs, id, own));
        if set.is_empty() && uses {
            break;
        }
        found.extend(set);
    }
    found
}

fn is_steady(exprs: &Exprs, value: ExprId, is_kept: bool) -> bool {
    let mut found = true;
    walk(exprs, value, &mut |id| {
        found &= match &exprs[id].kind {
            ExprKind::Call(_) | ExprKind::Await(_) | ExprKind::Name(_) => false,
            ExprKind::List(_) | ExprKind::Dict(_) | ExprKind::Set(_) => is_kept,
            _ => true,
        };
    });
    found
}

fn start_of<'a>(exprs: &Exprs, init: &'a ast::Function) -> Option<&'a Stmt> {
    let mut body = init.body.iter().filter(|stmt| !is_docstring(exprs, stmt));
    let first = body.next()?;
    if starts_base(exprs, first) { body.next().or(Some(first)) } else { Some(first) }
}

impl World<'_> {
    pub(super) fn told_body_values(&mut self, of: &Decl) {
        if self.is_members(of.at) || self.is_keyed(of.at) || self.is_error_class(of.at) {
            return;
        }
        let all = given(of.exprs, &of.decl.body);
        let is_field = |one: &Given| one.annotation.is_none_or(|id| !self.is_shared_value(0, id));
        let mut all: Vec<Given> =
            all.into_iter().filter(|one| is_field(one) && **one.name != *"__slots__").collect();
        let own = &of.decl.name;
        if of.is_data() {
            all.retain(|one| one.annotation.is_some());
            if let (Some(first), true) = (all.first(), of.method("__init__").is_some()) {
                let why = "has a value in the class body, and";
                let text = format!("`{}` {why} `{own}` has an `__init__` of its own", first.name);
                let help = format!(
                    "set `self.{}` in `__init__`, and leave its value out of the class body",
                    first.name
                );
                let fix = self.started(of, &all).unwrap_or_else(|| Fix::help(help));
                self.error_with(Code::InvalidClassDefinition, first.stmt.span, text, fix);
            }
            return;
        }
        if !of.decl.decorators.is_empty() {
            return;
        }
        let stored = self.stored_below(of.at);
        all.retain(|one| stored.contains(one.name));
        let Some(first) = all.first() else { return };
        let why = "has a value in the class body, which every object shares, and a method sets it on one";
        let text = format!("`{}` {why}", first.name);
        let help = format!("set `self.{}` in `__init__`, and leave it out of the class body", first.name);
        let fix = self.moved(of, &all).unwrap_or_else(|| Fix::help(help));
        self.errors.push(Diagnostic::new(Code::InvalidClassDefinition, first.stmt.span, text).with(fix));
        self.loose.insert(of.at, all.iter().map(|one| one.name.clone()).collect());
    }

    fn below(&self, at: usize) -> Vec<usize> {
        let own = self.classes_of(PROGRAM);
        (0..own).filter(|one| *one != at && self.lineage(*one).contains(&at)).collect()
    }

    pub(super) fn stored_by(&self, at: usize) -> BTreeSet<Name> {
        let exprs = &self.units[PROGRAM].module.exprs;
        let methods = self.class_decls[at].decl.body.iter().filter_map(|stmt| match &stmt.kind {
            StmtKind::Function(one) => Some(own_stores(exprs, one)),
            _ => None,
        });
        methods.flatten().cloned().collect()
    }

    fn stored_below(&self, at: usize) -> BTreeSet<Name> {
        self.below(at).into_iter().chain([at]).flat_map(|home| self.stored_by(home)).collect()
    }

    fn stays_shared(&self, of: &Decl, all: &[Given], kept: &BTreeSet<&Name>) -> bool {
        let family: Vec<usize> = self.below(of.at);
        let exprs = of.exprs;
        let is_it = |name: &Name| all.iter().any(|one| one.name == name);
        let is_moved = |name: &Name| is_it(name) && !kept.contains(name);
        let given_below = family.iter().any(|at| {
            let body = &self.class_decls[*at].decl.body;
            given(exprs, body).iter().any(|one| is_moved(one.name))
        });
        let is_built = family.iter().all(|at| {
            let decl = self.class_decls[*at].decl;
            let (_, span) = self.units[PROGRAM].found.classes[*at];
            let below = Decl { at: *at, decl, exprs, header: span };
            decl.bases.len() == 1
                && match below.method("__init__") {
                    Some((init, _)) => init.body.iter().any(|stmt| starts_base(exprs, stmt)),
                    None => decl.decorators.is_empty(),
                }
        });
        let names: Vec<&Name> =
            family.iter().map(|at| &self.class_decls[*at].decl.name).chain([&of.decl.name]).collect();
        let mut on_class = false;
        let mut look = |id: ExprId| {
            if let ExprKind::Attribute(base, name) = &exprs[id].kind {
                let is_class = match &exprs[*base].kind {
                    ExprKind::Name(name) => names.contains(&name) || **name == *"cls",
                    ExprKind::Call(call) => is_named(exprs, call.callee, "type"),
                    _ => false,
                };
                on_class |= is_class && is_it(name);
            }
        };
        crate::class::unset::each_inside(&self.units[PROGRAM].module.body, &mut |stmt| {
            parts(stmt).into_iter().for_each(|id| walk(exprs, id, &mut look));
        });
        given_below || !is_built || on_class
    }

    fn line(&self, of: &Decl, one: &Given, own: &str) -> String {
        let text = |id: ExprId| self.input.sources.text(of.exprs[id].span);
        let kind = one.annotation.map(|id| text(id).to_owned()).or_else(|| match &of.exprs[one.value].kind {
            ExprKind::Literal(value) => Some(crate::func::signatures::literal_type(value))
                .filter(|kind| !matches!(kind, Type::None | Type::Unknown))
                .map(|kind| kind.to_string()),
            _ => None,
        });
        let kind = kind.map_or_else(String::new, |kind| format!(": {kind}"));
        format!("{own}.{}{kind} = {}", one.name, text(one.value))
    }

    fn gone(&self, span: Span) -> Edit {
        let sources = self.input.sources;
        let rest = sources.text(span.at_end().to(sources.line_end(span)));
        let long = rest.len() - rest.trim_start_matches([' ', ';']).len();
        let (is_first, is_last) = (sources.indent(span).is_some(), rest.trim().is_empty());
        let span = if is_first && is_last {
            sources.whole_lines(span)
        } else {
            Span { end: span.end + types::syntax::diagnostics::small(long), ..span }
        };
        Edit { span, text: String::new() }
    }

    fn before(&self, stmt: &Stmt, lines: &[String]) -> Edit {
        let between = self.input.sources.indent(stmt.span).map_or("; ".to_owned(), |one| format!("\n{one}"));
        let text = lines.iter().map(|line| format!("{line}{between}")).collect();
        Edit { span: stmt.span.at_start(), text }
    }

    fn moved(&self, of: &Decl, all: &[Given]) -> Option<Fix> {
        let init = of.method("__init__").map(|(init, _)| init);
        let kept = init.map(|init| set_first(of.exprs, init)).unwrap_or_default();
        let is_steady = all.iter().all(|one| is_steady(of.exprs, one.value, kept.contains(one.name)));
        if !is_steady || self.stays_shared(of, all, &kept) {
            return None;
        }
        let moved: Vec<&Given> = all.iter().filter(|one| !kept.contains(one.name)).collect();
        let mut edits: Vec<Edit> = all.iter().map(|one| self.gone(one.stmt.span)).collect();
        if moved.is_empty() {
            return Some(Fix::unsafe_one("take it out: `__init__` sets it", edits));
        }
        if let Some(init) = init {
            let own = &init.params.first()?.name;
            let lines: Vec<String> = moved.iter().map(|one| self.line(of, one, own)).collect();
            edits.push(self.before(start_of(of.exprs, init)?, &lines));
        } else {
            let (last, edit) = moved.last().zip(edits.last_mut())?;
            edit.text = self.new_init(of, last, &moved)?;
        }
        Some(Fix::unsafe_one("set it in `__init__`", edits))
    }

    fn new_init(&self, of: &Decl, last: &Given, moved: &[&Given]) -> Option<String> {
        let is_bare = self.lineage(of.at).into_iter().all(|at| {
            let one = &self.class_decls[at];
            let (has_init, is_plain) = (one.method("__init__").is_some(), one.decl.decorators.is_empty());
            one.in_program() && !has_init && is_plain
        });
        let indent = self.input.sources.indent(last.stmt.span).filter(|_| is_bare)?;
        let inner = indent.repeat(2);
        let base = (!of.decl.bases.is_empty()).then(|| "super().__init__()".to_owned());
        let lines = base.into_iter().chain(moved.iter().map(|one| self.line(of, one, "self")));
        let body: String = lines.map(|line| format!("{inner}{line}\n")).collect();
        Some(format!("\n{indent}def __init__(self) -> None:\n{body}"))
    }

    fn started(&self, of: &Decl, all: &[Given]) -> Option<Fix> {
        let (init, _) = of.method("__init__")?;
        let kept = set_first(of.exprs, init);
        let is_plain = |one: &Given| {
            let held = &of.exprs[one.value].kind;
            matches!(held, ExprKind::Literal(_)) && one.annotation.is_some()
        };
        if !all.iter().all(is_plain) || self.stays_shared(of, all, &kept) {
            return None;
        }
        let own = &init.params.first()?.name;
        let text = |id: ExprId| self.input.sources.text(of.exprs[id].span);
        let mut edits: Vec<Edit> = all
            .iter()
            .filter_map(|one| {
                let start = of.exprs[one.annotation?].span.at_end();
                Some(Edit { span: start.to(one.stmt.span.at_end()), text: String::new() })
            })
            .collect();
        let left = all.iter().filter(|one| !kept.contains(one.name));
        let lines: Vec<String> =
            left.map(|one| format!("{own}.{} = {}", one.name, text(one.value))).collect();
        if lines.is_empty() {
            return Some(Fix::unsafe_one("leave its value out: `__init__` sets it", edits));
        }
        edits.push(self.before(start_of(of.exprs, init)?, &lines));
        Some(Fix::unsafe_one("set it in `__init__`", edits))
    }
}
