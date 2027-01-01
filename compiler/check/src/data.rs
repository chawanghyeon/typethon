use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name, Passing};
use types::{ClassId, ExprId, ExprKind, Field, StmtKind, Type};

use crate::context::FnCx;
use crate::funcs::has;
use crate::world::World;
use crate::{Checked, Failed};

#[derive(Clone, Copy)]
pub(crate) struct Rule {
    pub(crate) home: usize,
    pub(crate) value: Option<ast::ExprId>,
    pub(crate) factory: Option<ast::ExprId>,
    pub(crate) is_given: bool,
    pub(crate) by_name: bool,
    pub(crate) shows: bool,
    pub(crate) compares: bool,
    pub(crate) is_inner: bool,
    pub(crate) may_lack: bool,
}

#[derive(Clone, Copy, Default)]
pub(crate) struct Data {
    pub(crate) equals: bool,
    pub(crate) shows: bool,
    pub(crate) orders: bool,
    pub(crate) is_frozen: bool,
    pub(crate) by_name: bool,
    pub(crate) is_record: bool,
    pub(crate) is_keyed: bool,
}

pub(crate) fn word(call: &ast::Call, name: &str) -> Option<ast::ExprId> {
    call.keywords.iter().find(|word| word.name.as_deref() == Some(name)).map(|word| word.value)
}

fn says(exprs: &ast::Exprs, call: &ast::Call, name: &str, other: bool) -> bool {
    match word(call, name).map(|id| &exprs[id].kind) {
        Some(Ast::Literal(Literal::Bool(yes))) => *yes,
        _ => other,
    }
}

impl Data {
    pub(crate) fn of(exprs: &ast::Exprs, decl: &ast::Class) -> Option<Self> {
        let is_record = |base: &ast::ExprId| match &exprs[*base].kind {
            Ast::Name(name) | Ast::Attribute(_, name) => &**name == "NamedTuple",
            _ => false,
        };
        if decl.bases.iter().any(is_record) {
            return Some(Self {
                equals: true,
                shows: true,
                orders: true,
                is_frozen: true,
                by_name: false,
                is_record: true,
                is_keyed: false,
            });
        }
        if !has(exprs, &decl.decorators, "dataclass") {
            return None;
        }
        let call = decl.decorators.iter().find_map(|id| match &exprs[*id].kind {
            Ast::Call(call) if has(exprs, &[call.callee], "dataclass") => Some(call),
            _ => None,
        });
        let plain = Self { equals: true, shows: true, ..Self::default() };
        Some(call.map_or(plain, |call| Self {
            equals: says(exprs, call, "eq", true),
            shows: says(exprs, call, "repr", true),
            orders: says(exprs, call, "order", false),
            is_frozen: says(exprs, call, "frozen", false),
            by_name: says(exprs, call, "kw_only", false),
            is_record: false,
            is_keyed: false,
        }))
    }
}

impl Rule {
    pub(crate) fn new(exprs: &ast::Exprs, home: usize, value: Option<ast::ExprId>, by_name: bool) -> Self {
        let mut rule = Self {
            home,
            value,
            factory: None,
            is_given: true,
            by_name,
            shows: true,
            compares: true,
            is_inner: false,
            may_lack: false,
        };
        if let Some(id) = value
            && let Ast::Call(call) = &exprs[id].kind
            && has(exprs, &[call.callee], "field")
        {
            rule.value = word(call, "default");
            rule.factory = word(call, "default_factory");
            rule.is_given = says(exprs, call, "init", true);
            rule.shows = says(exprs, call, "repr", true);
            rule.compares = says(exprs, call, "compare", true);
            rule.by_name = says(exprs, call, "kw_only", by_name);
        }
        rule
    }

    pub(crate) fn beside(self) -> Self {
        Self { is_given: false, shows: false, compares: false, ..self }
    }

    pub(crate) fn has_default(&self) -> bool {
        self.value.is_some() || self.factory.is_some()
    }
}

pub(crate) struct Shape {
    pub(crate) name: Name,
    pub(crate) fields: Vec<Field>,
    pub(crate) rules: Vec<Rule>,
}

impl World<'_> {
    pub(crate) fn shape_of(&self, class: ClassId) -> Shape {
        let known = &self.classes[class];
        let rules = self.infos[large(class.0)].rules.clone();
        Shape { name: known.name.clone(), fields: known.fields.clone(), rules }
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn made_of_fields(
        &mut self,
        class: ClassId,
        (call, given): (&ast::Call, Vec<Option<ExprId>>),
        span: Span,
    ) -> Checked<ExprId> {
        let Shape { name, fields, rules } = self.world.shape_of(class);
        let mut order: Vec<usize> = (0..fields.len()).filter(|at| rules[*at].is_given).collect();
        order.sort_by_key(|at| rules[*at].by_name);
        if let Some((call, given, kept)) =
            self.untabled(call, &given, |cx| Ok(cx.aim_of_fields(class, &order)))?
        {
            let made = self.made_of_fields(class, (&call, given), span)?;
            return Ok(self.after_all(kept, made, span));
        }
        let declared = order.iter().map(|at| {
            let how = if rules[*at].by_name { Passing::Keyword } else { Passing::Either };
            (fields[*at].name.clone(), how, rules[*at].has_default())
        });
        let written = self.placed(&name, &declared.collect::<Vec<_>>(), call, span)?;
        let mut parts: Vec<Option<ExprId>> = vec![None; fields.len()];
        let mut out = Vec::new();
        let is_error = self.takes_anything_above(class)?;
        let runs = is_error || rules.iter().any(|rule| rule.factory.is_some());
        for (number, (at, id)) in written.iter().enumerate() {
            let at = order[*at];
            let wanted = &fields[at].kind;
            let known = given.get(number).copied().flatten();
            let made = known.map_or_else(|| self.expected(*id, Some(wanted)), Ok)?;
            let Some(fitted) = self.fitted(made, wanted) else {
                let got = self.of(made);
                if wanted.is_unknown() {
                    return Err(Failed);
                }
                let text = format!("argument {} of `{name}` must be {wanted}, got {got}", number + 1);
                return self.fail(Code::InvalidArgumentType, self.exprs[*id].span, text);
            };
            parts[at] = Some(if runs || at != number {
                let (local, read) = self.kept(fitted);
                out.push(StmtKind::Set(local, fitted));
                read
            } else {
                fitted
            });
        }
        if is_error {
            let given =
                written.iter().take(call.args.len()).filter_map(|(at, _)| parts[order[*at]]).collect();
            self.error_parts(class, given, (&mut parts, &mut out), span)?;
        }
        self.made_of_parts(class, parts, out, span)
    }

    pub(crate) fn made_of_parts(
        &mut self,
        class: ClassId,
        parts: Vec<Option<ExprId>>,
        out: Vec<StmtKind>,
        span: Span,
    ) -> Checked<ExprId> {
        let Shape { name, fields, rules } = self.world.shape_of(class);
        let mut made = Vec::new();
        for (at, part) in parts.into_iter().enumerate() {
            made.push(match part {
                Some(part) => part,
                None if rules[at].has_default() => self.field_default(class, rules[at], &fields[at].kind)?,
                None => {
                    let text = format!("`{}` of `{name}` is not set before it is read", fields[at].name);
                    return self.fail(Code::MissingAnnotation, span, text);
                }
            });
        }
        let made = self.add(ExprKind::Make(made), self.world.own_type(class), span);
        self.after_init(class, made, out, span)
    }

    fn after_init(
        &mut self,
        class: ClassId,
        made: ExprId,
        mut out: Vec<StmtKind>,
        span: Span,
    ) -> Checked<ExprId> {
        let mut made = made;
        if self.starts_more(class)
            && let Some(func) = self.world.method(class, "__post_init__")
        {
            let (local, read) = self.kept(made);
            out.push(StmtKind::Set(local, made));
            let done = self.add(ExprKind::Call(func, vec![read]), Type::None, span);
            self.result_of(func, span)?;
            out.push(StmtKind::Expr(done));
            made = read;
        }
        let made = if out.is_empty() { made } else { self.blocked(out, made, span) };
        Ok(self.opened(made))
    }

    fn starts_more(&self, class: ClassId) -> bool {
        let lineage = self.world.lineage(self.world.infos[large(class.0)].decl);
        let is_data = |decl: &usize| {
            let class = &self.world.class_decls[*decl];
            Data::of(&self.world.units[class.unit].module.exprs, class.decl).is_some()
        };
        let maker = lineage.into_iter().find(is_data);
        let above = maker.map_or(Vec::new(), |maker| self.world.lineage(maker));
        above.into_iter().any(|decl| self.world.class_decls[decl].method("__post_init__").is_some())
    }

    pub(crate) fn field_default(&mut self, class: ClassId, rule: Rule, wanted: &Type) -> Checked<ExprId> {
        let outer = (self.scope.unit, self.exprs);
        let names = std::mem::take(&mut self.names);
        let stored = std::mem::take(&mut self.stored);
        self.scope.unit = rule.home;
        self.exprs = &self.world.units[rule.home].module.exprs;
        let made = match (rule.value, rule.factory) {
            (Some(value), _) => self.default_value(class, value, wanted),
            (_, Some(factory)) => self.made_by_factory(factory, wanted),
            _ => Err(Failed),
        };
        let fitted = made.and_then(|made| self.fitted(made, wanted).ok_or(Failed));
        (self.scope.unit, self.exprs) = outer;
        (self.names, self.stored) = (names, stored);
        fitted
    }

    fn default_value(&mut self, class: ClassId, value: ast::ExprId, wanted: &Type) -> Checked<ExprId> {
        let earlier = match &self.exprs[value].kind {
            Ast::Name(name) => self.earlier_value(class, value, name),
            _ => None,
        };
        let made = self.expected(earlier.unwrap_or(value), Some(wanted))?;
        let of = self.of(made);
        if !self.scope.in_program() || self.world.classes.is_shared(&of) {
            return Ok(made);
        }
        let span = self.exprs[value].span;
        let shown = self.world.input.sources.text(span).to_owned();
        let new = match self.exprs[value].kind {
            Ast::Name(_) => format!("{shown}.copy()"),
            _ => shown.clone(),
        };
        let owner = self.world.classes[class].name.clone();
        let text = format!(
            "every `{owner}` would share the one `{shown}`, and CPython rejects a list, dict or set here"
        );
        let fix = Fix::help(format!("write `field(default_factory=lambda: {new})`"));
        self.fail_with(Code::InvalidConstant, span, text, fix)
    }

    fn earlier_value(&self, class: ClassId, value: ast::ExprId, name: &Name) -> Option<ast::ExprId> {
        let at = self.exprs[value].span;
        let lineage = self.world.lineage(self.world.infos[large(class.0)].decl);
        let holds = |stmt: &ast::Stmt| {
            stmt.span.file == at.file && stmt.span.start <= at.start && at.end <= stmt.span.end
        };
        let home = lineage
            .into_iter()
            .map(|decl| self.world.class_decls[decl].decl)
            .find(|decl| decl.body.iter().any(holds))?;
        let is_it = |target: &ast::ExprId| matches!(&self.exprs[*target].kind, Ast::Name(n) if n == name);
        let before = home.body.iter().take_while(|stmt| !holds(stmt));
        let given = before.filter_map(|stmt| match &stmt.kind {
            ast::StmtKind::Assign(targets, given) if targets.iter().any(is_it) => Some(*given),
            ast::StmtKind::Annotated { target, value: Some(given), .. } if is_it(target) => Some(*given),
            _ => None,
        });
        given.last()
    }

    fn made_by_factory(&mut self, factory: ast::ExprId, wanted: &Type) -> Checked<ExprId> {
        if let Ast::Lambda(made) = &self.exprs[factory].kind
            && let Some(body) = made.answer()
        {
            return self.expected(body, Some(wanted));
        }
        let call = ast::Call { callee: factory, args: Vec::new(), keywords: Vec::new() };
        self.call(&call, Some(wanted), self.exprs[factory].span)
    }

    pub(crate) fn data_of(&self, of: &Type) -> Option<(Data, Name)> {
        let info = &self.world.infos[large(of.class()?.0)];
        info.data.map(|data| (data, info.shown.clone()))
    }
}
