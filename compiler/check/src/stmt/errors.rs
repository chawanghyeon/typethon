use types::syntax::diagnostics::{Code, Edit, Fix, Span, large, small};
use types::syntax::{self as ast, ExprKind as AstKind, Literal, Name};
use types::{ClassId, ExprId, ExprKind, FuncId, Handler, LocalId, Mode, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::class::unset::is_named;
use declare::kind::errors::BASE;
use declare::name::names::classes;
use declare::read::flow::each_stmt;
use declare::read::given::stored;
use declare::world::in_program;

type ErrorTexts = (Vec<StmtKind>, Option<ExprId>, Option<ExprId>);

const NOT_CLASSES: &str =
    "`except` takes an exception class or a tuple of them, as in `except (KeyError, IndexError):`";

type Given = Vec<(usize, ExprId)>;

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn error_class(&mut self) -> Checked<ClassId> {
        let decl = self.world.library_class(BASE).ok_or(Failed)?;
        Ok(self.world.class(decl, Vec::new()))
    }

    pub(crate) fn is_error(&mut self, of: &Type) -> Checked<bool> {
        let base = self.error_class()?;
        Ok(of.class().is_some_and(|class| self.world.classes.is_below(class, base)))
    }

    pub(super) fn raised(
        &mut self,
        what: Option<ast::ExprId>,
        cause: Option<ast::ExprId>,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        let Some(what) = what else {
            return match self.caught.last() {
                Some(caught) => self.raised_again(*caught, span),
                None => {
                    let text =
                        "a bare `raise` re-raises the exception being handled, so it belongs inside `except`";
                    self.fail(Code::InvalidRaise, span, text)
                }
            };
        };
        let made = self.error_at(what, span)?;
        let of = self.of(made);
        if self.is_package(&of) {
            return Ok(vec![StmtKind::Raise(self.thrown_outside(made, cause, span)?)]);
        }
        if !self.is_error(&of)? {
            let text = format!("`raise` takes an exception, got {of}");
            return self.fail(Code::InvalidRaise, span, text);
        }
        if matches!(self.exprs[what].kind, AstKind::Attribute(..) | AstKind::Subscript(..))
            && self.lends(made)
            && of.class().is_some_and(|class| {
                self.world.class_decls[self.world.infos[large(class.0)].decl].in_program()
            })
        {
            let shown = self.world.text(self.scope.unit, what);
            let text = format!("`raise` takes the exception, and `{shown}` stays in its owner; raise a copy");
            let copied = self.world.copied();
            let help = if copied.ends(&of) {
                Fix::help("raise a new exception with the same text")
            } else {
                copied.fix((&of, shown), self.exprs[what].span, "raise")
            };
            return self.fail_with(Code::MoveOutOfBorrow, self.exprs[what].span, text, help);
        }
        let cause = cause.map(|cause| self.cause_at(cause, span)).transpose()?;
        let (mut out, made) = self.caused(made, cause, span)?;
        out.push(StmtKind::Raise(made));
        Ok(out)
    }

    fn cause_at(&mut self, id: ast::ExprId, span: Span) -> Checked<ExprId> {
        let made = self.error_at(id, span)?;
        let of = self.of(made);
        for one in of.members() {
            if *one != Type::None && !self.is_error(one)? {
                let text = format!("`from` takes an exception or `None`, got {of}");
                return self.fail(Code::InvalidRaise, self.exprs[id].span, text);
            }
        }
        Ok(made)
    }

    pub(super) fn error_at(&mut self, id: ast::ExprId, span: Span) -> Checked<ExprId> {
        let Some(decl) = self.class_at(id) else {
            let named = match &self.exprs[id].kind {
                AstKind::Call(call) => call.callee,
                _ => id,
            };
            if let AstKind::Name(name) = &self.exprs[named].kind
                && self.is_unheard(name)
            {
                let span = self.exprs[named].span;
                return if self.world.absent(name, span) { Err(Failed) } else { self.no_error(name, span) };
            }
            return self.expr(id);
        };
        let none = ast::Call { callee: id, args: Vec::new(), keywords: Vec::new() };
        self.construct(decl, &none, span)
    }

    pub(crate) fn asserted(
        &mut self,
        test: ast::ExprId,
        message: Option<ast::ExprId>,
    ) -> Checked<Vec<StmtKind>> {
        let span = self.exprs[test].span;
        let (test, known) = self.tested(test)?;
        let outer = self.narrowed.clone();
        self.narrow(&known.1);
        let text = message.map(|id| self.expr(id)).transpose();
        self.narrowed = outer;
        self.narrow(&known.0);
        let text = text?;
        if let Some(text) = text.filter(|text| self.of(*text) != Type::Str) {
            let span = self.tree[text].span;
            return self.fail(Code::InvalidArgumentType, span, "an assert message must be a str");
        }
        let args = text.into_iter().collect();
        let decl = self.world.library_class(classes::ASSERTION_ERROR).ok_or(Failed)?;
        let class = self.world.class(decl, Vec::new());
        let made = self.made_error(class, args, span)?;
        let raise = Stmt { kind: StmtKind::Raise(made), span };
        Ok(vec![StmtKind::If(test, Vec::new(), vec![raise])])
    }

    pub(crate) fn tried(&mut self, tried: &'a ast::Try, span: Span) -> Checked<Vec<StmtKind>> {
        self.guard();
        self.guard();
        let left = self.left_ways();
        let body = self.block(&tried.body);
        let before = self.unguard();
        let other = self.block(&tried.other);
        let mut ways = vec![(self.reached, self.narrowed.clone())];
        let mut handlers = Vec::new();
        if tried.is_group {
            self.narrowed.clone_from(&before);
            handlers.push(self.grouped(&tried.handlers, span));
            ways.push((self.reached, self.narrowed.clone()));
        }
        let plain = if tried.is_group {
            Ok(Vec::new())
        } else {
            self.handlers((&tried.body, &tried.handlers), &before, &mut ways)
        };
        self.meet(ways);
        let last = self.last_block(&tried.last, left);
        let mut handlers = handlers.into_iter().collect::<Checked<Vec<Handler>>>()?;
        handlers.extend(plain?);
        let kind = StmtKind::Try(body, handlers, other);
        let whole = if tried.handlers.is_empty() { kind_body(kind) } else { vec![Stmt { kind, span }] };
        if last.is_empty() {
            return Ok(whole.into_iter().map(|stmt| stmt.kind).collect());
        }
        Ok(vec![StmtKind::Finally(whole, last)])
    }

    pub(crate) fn classes_caught(&mut self, handler: &ast::Handler) -> Checked<Vec<ClassId>> {
        let Some(class) = handler.class else {
            let text = "a bare `except:` names no exception";
            let help = "write `except BaseException:`, which catches the same; `except Exception:` catches no exit or Ctrl-C";
            let end = handler.span.start + small("except".len());
            let edit =
                Edit { span: Span { start: end, end, ..handler.span }, text: " BaseException".to_owned() };
            return self.fail_with(Code::InvalidExcept, handler.span, text, Fix::safe(help, vec![edit]));
        };
        let whole = self.second_name(class).unwrap_or(class);
        if let AstKind::Tuple(all) = &self.exprs[whole].kind {
            let is_tuple = |id: ast::ExprId| matches!(self.exprs[id].kind, AstKind::Tuple(_));
            let inner = all.iter().find(|one| is_tuple(self.second_name(**one).unwrap_or(**one)));
            if let Some(inner) = inner {
                return self.fail(Code::InvalidExcept, self.exprs[*inner].span, NOT_CLASSES);
            }
        }
        let mut classes = Vec::new();
        for id in self.each_class(class) {
            match self.classes_held(id) {
                Some(held) => classes.extend(held),
                None => classes.push(self.named_error(id)?),
            }
        }
        Ok(classes)
    }

    fn classes_held(&self, id: ast::ExprId) -> Option<Vec<ClassId>> {
        let name = self.exprs[id].name()?;
        match self.scope.vars.iter().find(|(var, _)| var == name) {
            Some((_, Type::Tuple(all))) => Some(all.iter().filter_map(Type::class).collect()),
            _ => None,
        }
    }

    pub(crate) fn error_classes(&mut self, given: ast::ExprId) -> Checked<Vec<Type>> {
        let all = match self.exprs[given].kind {
            AstKind::Star(all) => all,
            _ => given,
        };
        let mut classes = Vec::new();
        for id in self.each_class(all) {
            let told = self.exprs[id].name().and_then(|name| self.own_class(name));
            let class = told.map_or_else(|| self.named_error(id), Ok)?;
            classes.push(self.world.type_of(class));
        }
        Ok(classes)
    }

    pub(crate) fn takes_classes(&self, unit: usize, annotation: Option<ast::ExprId>) -> Option<ast::ExprId> {
        let exprs = &self.world.units[unit].module.exprs;
        annotation.filter(|id| match exprs[*id].kind {
            AstKind::Subscript(of, _) => !in_program(unit) && is_named(exprs, of, "type"),
            _ => false,
        })
    }

    pub(super) fn handler(&mut self, tried: &[ast::Stmt], handler: &'a ast::Handler) -> Checked<Handler> {
        let classes = self.classes_caught(handler)?;
        let of = match classes.as_slice() {
            [only] => *only,
            _ => self.error_class()?,
        };
        let caught = self.caught_as(handler, self.world.type_of(of));
        let body = self.with_stop((tried, handler), &classes, |cx| cx.handles(handler, caught))?;
        Ok(Handler { classes, caught, body })
    }

    pub(crate) fn caught_as(&mut self, handler: &ast::Handler, of: Type) -> LocalId {
        let name = handler.name.clone().unwrap_or(Name::from(""));
        self.local(&name, of, handler.span)
    }

    pub(crate) fn handles(&mut self, handler: &'a ast::Handler, caught: LocalId) -> Checked<Vec<Stmt>> {
        let named = self.named_apart(handler, caught);
        let held = named.as_ref().map_or(caught, |(local, _)| *local);
        let first = named.map(|(_, kind)| Stmt { kind, span: handler.span });
        self.handled((handler, caught), (held, first.into_iter().collect()))
    }

    pub(super) fn handled(
        &mut self,
        (handler, caught): (&'a ast::Handler, LocalId),
        (held, before): (LocalId, Vec<Stmt>),
    ) -> Checked<Vec<Stmt>> {
        let outer = handler.name.as_ref().and_then(|name| self.names.insert(name.clone(), held));
        let outer = outer.filter(|outer| large(outer.0) >= self.modes.len() || !self.is_borrowed(*outer));
        self.caught.push(caught);
        let gone = outer.map(|outer| Stmt { kind: StmtKind::Delete(outer), span: handler.span });
        let first = gone.into_iter().chain(before);
        let body: Vec<Stmt> = first.chain(self.block(&handler.body)).collect();
        self.caught.pop();
        let body = self.chained((caught, body), &handler.body, handler.span)?;
        if let Some(name) = &handler.name {
            self.names.remove(name);
            self.names.extend(outer.map(|outer| (name.clone(), outer)));
        }
        Ok(body)
    }

    fn named_apart(&mut self, handler: &ast::Handler, caught: LocalId) -> Option<(LocalId, StmtKind)> {
        let name = handler.name.as_ref()?;
        let (mut is_raised, mut is_gone) = (false, stored(self.exprs, &handler.body).contains(name));
        each_stmt(&handler.body, &mut |stmt| match &stmt.kind {
            ast::StmtKind::Raise(None, _) => is_raised = true,
            ast::StmtKind::Delete(all) => {
                let is_it =
                    |id: &ast::ExprId| matches!(&self.exprs[*id].kind, AstKind::Name(one) if one == name);
                is_gone |= all.iter().any(is_it);
            }
            _ => {}
        });
        if !is_raised || !is_gone {
            return None;
        }
        let known = &mut self.locals[large(caught.0)];
        known.name = Name::from("");
        let of = known.kind.clone();
        let named = self.local(name, of, handler.span);
        let read = self.local_read(caught, handler.span);
        Some((named, StmtKind::Set(named, read)))
    }

    pub(super) fn named_error(&mut self, id: ast::ExprId) -> Checked<ClassId> {
        let span = self.exprs[id].span;
        if let Some(decl) = self.class_at(id) {
            let class = self.world.class(decl, Vec::new());
            let kind = self.world.type_of(class);
            if self.is_error(&kind)? {
                return Ok(class);
            }
        }
        if let AstKind::Name(name) = &self.exprs[id].kind
            && self.world.bound(self.scope.unit, name).is_none()
        {
            return if self.world.absent(name, span) { Err(Failed) } else { self.no_error(name, span) };
        }
        self.fail(Code::InvalidExcept, span, NOT_CLASSES)
    }

    pub(crate) fn takes_anything(&self, class: ClassId) -> bool {
        let home = self.world.find_method(class, "__init__").map(|(home, _)| home);
        home.is_some() && home == self.world.library_class(BASE)
    }

    pub(crate) fn told_by_call(
        &mut self,
        id: FuncId,
        made: &mut [(usize, ExprId)],
        by_place: usize,
        span: Span,
    ) -> Checked<(Vec<StmtKind>, Given)> {
        let func = self.world.func(id);
        let class = func.scope.own.as_ref().and_then(Type::class).ok_or(Failed)?;
        let params = func.params.clone().ok_or(Failed)?;
        let (mut out, mut reads) = (Vec::new(), Vec::new());
        for (number, (at, value)) in made.iter_mut().enumerate() {
            let is_kept = params[*at].mode == Mode::Keep;
            let (local, read) = if is_kept { self.kept(*value) } else { self.lent(*value) };
            out.push(if is_kept { StmtKind::Set(local, *value) } else { self.starts(local, *value) });
            *value = read;
            if number < by_place {
                reads.push(read);
            }
        }
        let (more, text, quoted) = self.error_texts(class, reads, span)?;
        out.extend(more);
        let first = params.len().checked_sub(2).ok_or(Failed)?;
        let told = [text, quoted].into_iter().zip(first..);
        Ok((out, told.filter_map(|(value, at)| value.map(|value| (at, value))).collect()))
    }

    pub(crate) fn made_error(&mut self, class: ClassId, given: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        let (mut out, text, quoted) = self.error_texts(class, given, span)?;
        let args = text.into_iter().chain(quoted).collect();
        let made = self.made_of(class, args, span)?;
        if out.is_empty() { Ok(made) } else { Ok(self.blocked(std::mem::take(&mut out), made, span)) }
    }

    pub(crate) fn takes_anything_above(&mut self, class: ClassId) -> Checked<bool> {
        let of = self.world.own_type(class);
        self.is_error(&of)
    }

    pub(crate) fn error_parts(
        &mut self,
        class: ClassId,
        given: Vec<ExprId>,
        (parts, out): (&mut [Option<ExprId>], &mut Vec<StmtKind>),
        span: Span,
    ) -> Checked<()> {
        let (starts, text, quoted) = self.error_texts(class, given, span)?;
        out.extend(starts);
        let empty = [Literal::Str("".into()), Literal::Str("()".into())];
        let fields = self.world.classes[class].fields.clone();
        for (at, made) in self.untold(span)?.into_iter().enumerate() {
            parts[at + 2] = Some(made);
        }
        for (at, (made, empty)) in [text, quoted].into_iter().zip(empty).enumerate() {
            let made = made.map_or_else(|| self.literal(&empty, span), Ok)?;
            parts[at] = Some(self.fitted(made, &fields[at].kind).ok_or(Failed)?);
        }
        Ok(())
    }

    fn error_texts(&mut self, class: ClassId, given: Vec<ExprId>, span: Span) -> Checked<ErrorTexts> {
        let quotes = self
            .world
            .library_class(classes::KEY_ERROR)
            .is_some_and(|key| self.world.lineage(self.world.infos[large(class.0)].decl).contains(&key));
        match given.as_slice() {
            [] => return Ok((Vec::new(), None, None)),
            [text] if self.of(*text) == Type::Str => {
                let none = self.literal(&Literal::None, span)?;
                let quoted = self.fitted(none, &Type::union([Type::Str, Type::None]));
                return Ok((Vec::new(), Some(*text), quoted));
            }
            _ => {}
        }
        let mut out = Vec::new();
        let mut reads = Vec::new();
        for value in given {
            let (local, read) = self.lent(value);
            out.push(self.starts(local, value));
            reads.push(read);
        }
        let made = self.listed_text(&reads, span)?;
        let (local, quoted) = self.kept(made);
        out.push(StmtKind::Set(local, made));
        let text = match reads.as_slice() {
            [only] if quotes => self.repr_text(*only, span)?,
            [only] => self.shown_text(*only, span)?,
            _ => quoted,
        };
        let wanted = Type::union([Type::Str, Type::None]);
        let quoted = self.fitted(quoted, &wanted).ok_or(Failed)?;
        Ok((out, Some(text), Some(quoted)))
    }

    fn listed_text(&mut self, parts: &[ExprId], span: Span) -> Checked<ExprId> {
        let (_, maker, start) = self.maker(span)?;
        let mut body = vec![start];
        for (at, part) in parts.iter().enumerate() {
            let before = self.text_literal(if at == 0 { "(" } else { ", " }, span);
            body.push(StmtKind::Expr(self.puts(maker, before, span)?));
            body.push(StmtKind::Expr(self.shows(*part, maker, span)?));
        }
        let last = self.text_literal(if parts.len() == 1 { ",)" } else { ")" }, span);
        body.push(StmtKind::Expr(self.puts(maker, last, span)?));
        self.made_text(maker, body, span)
    }

    pub(crate) fn made_object(&mut self, decl: usize, args: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        let class = self.world.class(decl, Vec::new());
        self.made_of(class, args, span)
    }

    pub(crate) fn made_of(&mut self, class: ClassId, args: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        let init = self.world.method(class, "__init__").ok_or(Failed)?;
        let result = self.result_of(init, span)?;
        let params = self.world.func(init).params.clone().ok_or(Failed)?;
        let mut given = args;
        for param in params.iter().skip(given.len()) {
            let value = param.default.clone().ok_or(Failed)?;
            let value = self.default(&value, span)?;
            given.push(self.fitted(value, &param.kind).ok_or(Failed)?);
        }
        let made = self.add(ExprKind::Call(init, given), result, span);
        Ok(self.opened(made))
    }
}

fn kind_body(kind: StmtKind) -> Vec<Stmt> {
    match kind {
        StmtKind::Try(body, _, other) => body.into_iter().chain(other).collect(),
        _ => Vec::new(),
    }
}
