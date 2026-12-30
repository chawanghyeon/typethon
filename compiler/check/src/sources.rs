use types::syntax::diagnostics::{Code, Span, large};
use types::syntax::{self as ast, Binary, Compare, ExprKind as Ast, Literal};
use types::{ExprId, ExprKind, FuncId, Hold, LocalId, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};

pub(crate) enum Gives {
    One(ExprId),
    Many(Vec<Self>),
}

pub(crate) struct Source {
    pub(crate) before: Vec<StmtKind>,
    pub(crate) test: ExprId,
    pub(crate) gives: Gives,
}

pub(crate) enum Around {
    Loop { before: Vec<StmtKind>, test: ExprId, binds: Vec<StmtKind> },
    If(ExprId),
}

pub(crate) fn wrapped(around: Vec<Around>, inner: Vec<StmtKind>, span: Span) -> Vec<StmtKind> {
    let all = |kinds: Vec<StmtKind>| kinds.into_iter().map(|kind| Stmt { kind, span }).collect::<Vec<_>>();
    around.into_iter().rev().fold(inner, |inner, one| match one {
        Around::If(test) => vec![StmtKind::If(test, all(inner), Vec::new())],
        Around::Loop { mut before, test, mut binds } => {
            binds.extend(inner);
            before.push(StmtKind::While(test, all(binds), Vec::new()));
            before
        }
    })
}

impl FnCx<'_, '_> {
    pub(crate) fn starts(&self, local: LocalId, value: ExprId) -> StmtKind {
        if self.locals[large(local.0)].hold == Hold::Ref {
            StmtKind::Refer(local, value)
        } else {
            StmtKind::Set(local, value)
        }
    }

    fn known_call(&self, id: ast::ExprId) -> Option<(&'static str, &ast::Call)> {
        let Ast::Call(call) = &self.exprs[id].kind else {
            return None;
        };
        let names = ["range", "enumerate", "zip", "reversed"];
        names.into_iter().find(|name| self.is_builtin(call.callee, name)).map(|name| (name, call))
    }

    pub(crate) fn source(&mut self, id: ast::ExprId) -> Checked<Source> {
        let span = self.exprs[id].span;
        if let Some((name, call)) = self.known_call(id) {
            let call = call.clone();
            return match name {
                "range" => self.range_source(&call.args, span),
                "enumerate" => self.numbered(&call, span),
                "zip" => self.side_by_side(&call, span),
                _ => self.turned(&call, span),
            };
        }
        if let Ast::Call(call) = &self.exprs[id].kind
            && let Ast::Attribute(of, name) = &self.exprs[call.callee].kind
            && call.args.is_empty()
            && let "items" | "keys" | "values" = &**name
        {
            let (of, name) = (*of, name.clone());
            let made = self.expr(of)?;
            if self.method_of(made, "value_at").is_some() {
                return self.entries(made, &name, span);
            }
        }
        let made = self.expr(id)?;
        self.object_source(made, span)
    }

    fn range_source(&mut self, args: &[ast::ExprId], span: Span) -> Checked<Source> {
        let [start, stop, step] = self.range_ends(args, span)?;
        let (mut before, mut read) = (Vec::new(), Vec::new());
        for value in [start, stop, step] {
            let (local, again) = self.kept(value);
            before.push(StmtKind::Set(local, value));
            read.push(again);
        }
        let count = self.library("range_length", read.clone(), span)?;
        let (kept, count_read) = self.kept(count);
        before.push(StmtKind::Set(kept, count));
        let (at, first) = self.counter_from(-1, span);
        before.push(first);
        let read_at = self.add(ExprKind::Local(at), Type::Int, span);
        let test = self.add(ExprKind::Compare(Compare::Less, read_at, count_read), Type::Bool, span);
        let test = self.stepped(at, 1, test, span);
        let value = self.library("range_at", vec![read[0], read_at, read[2]], span)?;
        Ok(Source { before, test, gives: Gives::One(value) })
    }

    pub(crate) fn counter_from(&mut self, start: i64, span: Span) -> (LocalId, StmtKind) {
        let local = self.hidden(Type::Int, span);
        let start = self.literal_int(start, span);
        (local, StmtKind::Set(local, start))
    }

    pub(crate) fn stepped(&mut self, local: LocalId, by: i64, then: ExprId, span: Span) -> ExprId {
        let read = self.add(ExprKind::Local(local), Type::Int, span);
        let by = self.literal_int(by, span);
        let next = self.add(ExprKind::Binary(Binary::Add, read, by), Type::Int, span);
        let of = self.of(then);
        self.add(ExprKind::Set(local, next, then), of, span)
    }

    fn numbered(&mut self, call: &ast::Call, span: Span) -> Checked<Source> {
        let word = call.keywords.iter().find(|word| word.name.as_deref() == Some("start"));
        let (items, start) = match (call.args.as_slice(), word) {
            ([items], None) => (*items, None),
            ([items, start], None) => (*items, Some(*start)),
            ([items], Some(start)) => (*items, Some(start.value)),
            _ => {
                return self.fail(
                    Code::InvalidArguments,
                    span,
                    "`enumerate` takes what it counts and a `start`",
                );
            }
        };
        let mut source = self.source(items)?;
        let start = match start {
            Some(start) => self.numbers("enumerate", &[start])?.first().copied().ok_or(Failed)?,
            None => self.literal_int(0, span),
        };
        let one = self.literal_int(1, span);
        let first = self.add(ExprKind::Binary(Binary::Sub, start, one), Type::Int, span);
        let (at, read) = self.kept(first);
        source.before.push(StmtKind::Set(at, first));
        let yes = self.add(ExprKind::Literal(Literal::Bool(true)), Type::Bool, span);
        let counted = self.stepped(at, 1, yes, span);
        source.test = self.add(ExprKind::And(source.test, counted), Type::Bool, span);
        source.gives = Gives::Many(vec![Gives::One(read), source.gives]);
        Ok(source)
    }

    fn side_by_side(&mut self, call: &ast::Call, span: Span) -> Checked<Source> {
        if !call.keywords.is_empty() {
            return self.unsupported("a keyword of `zip`", span);
        }
        let (mut before, mut gives) = (Vec::new(), Vec::new());
        let mut test = None;
        for id in &call.args {
            let one = self.source(*id)?;
            before.extend(one.before);
            gives.push(one.gives);
            test = Some(match test {
                Some(earlier) => self.add(ExprKind::And(earlier, one.test), Type::Bool, span),
                None => one.test,
            });
        }
        match test {
            Some(test) => Ok(Source { before, test, gives: Gives::Many(gives) }),
            None => self.fail(Code::InvalidArguments, span, "`zip` takes at least one argument"),
        }
    }

    fn turned(&mut self, call: &ast::Call, span: Span) -> Checked<Source> {
        let [of] = call.args[..] else {
            return self.fail(Code::InvalidArguments, span, "`reversed` takes one argument");
        };
        if let Some(("range", inner)) = self.known_call(of) {
            let args = inner.args.clone();
            let ends = self.range_ends(&args, span)?.to_vec();
            let list = self.library("range_turned", ends, span)?;
            return self.object_source(list, span);
        }
        let made = self.expr(of)?;
        let (local, read) = self.lent(made);
        let (Some(long), Some(item)) = (self.method_of(read, "__len__"), self.method_of(read, "at_spot"))
        else {
            let text = format!("cannot loop over reversed {}", self.of(made));
            return self.fail(Code::InvalidLoop, span, text);
        };
        let long = self.send(long, read, Vec::new(), span)?;
        let (at, at_read) = self.kept(long);
        let before = vec![self.starts(local, made), StmtKind::Set(at, long)];
        let test = self.is_spot(at_read, span);
        let test = self.stepped(at, -1, test, span);
        let item = self.send(item, read, vec![at_read], span)?;
        Ok(Source { before, test, gives: Gives::One(item) })
    }

    fn entries(&mut self, made: ExprId, name: &str, span: Span) -> Checked<Source> {
        let (mut source, read, at) = self.spots(made, span)?;
        let key = self.asked(read, "at_spot", at, span)?;
        let value = self.asked(read, "value_at", at, span)?;
        source.gives = match name {
            "keys" => Gives::One(key),
            "values" => Gives::One(value),
            _ => Gives::Many(vec![Gives::One(key), Gives::One(value)]),
        };
        Ok(source)
    }

    fn is_spot(&mut self, at: ExprId, span: Span) -> ExprId {
        let zero = self.literal_int(0, span);
        self.add(ExprKind::Compare(Compare::MoreEq, at, zero), Type::Bool, span)
    }

    fn asked(&mut self, of: ExprId, name: &str, at: ExprId, span: Span) -> Checked<ExprId> {
        let func = self.method_of(of, name).ok_or(Failed)?;
        self.send(func, of, vec![at], span)
    }

    fn spots(&mut self, made: ExprId, span: Span) -> Checked<(Source, ExprId, ExprId)> {
        let next = self.method_of(made, "next_spot").ok_or(Failed)?;
        self.spots_by(made, next, span)
    }

    fn spots_by(&mut self, made: ExprId, next: FuncId, span: Span) -> Checked<(Source, ExprId, ExprId)> {
        let (local, read) = self.lent(made);
        let start = self.starts(local, made);
        let (at, first) = self.counter_from(-1, span);
        let at_read = self.add(ExprKind::Local(at), Type::Int, span);
        let found = self.send(next, read, vec![at_read], span)?;
        let test = self.is_spot(at_read, span);
        let test = self.add(ExprKind::Set(at, found, test), Type::Bool, span);
        Ok((Source { before: vec![start, first], test, gives: Gives::Many(Vec::new()) }, read, at_read))
    }

    pub(crate) fn object_source(&mut self, made: ExprId, span: Span) -> Checked<Source> {
        let of = self.of(made);
        if of == Type::Str {
            let (next, item) = (self.world.library("str_next_spot")?, self.world.library("str_at_spot")?);
            let (mut source, read, at) = self.spots_by(made, next, span)?;
            source.gives = Gives::One(self.send(item, read, vec![at], span)?);
            return Ok(source);
        }
        if let Type::Tuple(all) = &of {
            let list = self.tuple_listed(made, all, span)?;
            return self.object_source(list, span);
        }
        if self.method_of(made, "next_spot").is_some() {
            let (mut source, read, at) = self.spots(made, span)?;
            let item = self.asked(read, "at_spot", at, span)?;
            if self.of(item).is_unknown() {
                return Err(Failed);
            }
            source.gives = Gives::One(item);
            return Ok(source);
        }
        if of.members().contains(&Type::None) && of != Type::None {
            return self.may_be_none("loop over it", made, span);
        }
        self.fail(Code::InvalidLoop, span, format!("cannot loop over {of}"))
    }

    pub(crate) fn joined_up(&mut self, gives: Gives, span: Span) -> ExprId {
        match gives {
            Gives::One(value) => value,
            Gives::Many(all) => {
                let parts: Vec<ExprId> = all.into_iter().map(|one| self.joined_up(one, span)).collect();
                let of = Type::Tuple(parts.iter().map(|part| self.of(*part)).collect());
                self.add(ExprKind::Make(parts), of, span)
            }
        }
    }

    pub(crate) fn take(
        &mut self,
        target: ast::ExprId,
        gives: Gives,
        from: ast::ExprId,
    ) -> Checked<Vec<StmtKind>> {
        let span = self.exprs[target].span;
        match (&self.exprs[target].kind, gives) {
            (Ast::Tuple(targets) | Ast::List(targets), Gives::Many(all)) if targets.len() == all.len() => {
                let mut out = Vec::new();
                for (one, gives) in targets.clone().into_iter().zip(all) {
                    out.extend(self.take(one, gives, from)?);
                }
                Ok(out)
            }
            (_, gives) => {
                let made = self.joined_up(gives, span);
                self.set_to(target, made, from)
            }
        }
    }
}
