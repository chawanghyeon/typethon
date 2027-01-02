use diagnostics::Span;

use crate::Reader;
use crate::exprs::arrow;
use crate::tree::{
    Binary, Call, Expr, ExprId, ExprKind, Function, Later, Literal, Loop, Many, Name, Over, Param, Passing,
    Stmt, StmtKind,
};

const READERS: [&str; 6] = ["iter", "map", "filter", "zip", "enumerate", "reversed"];

const WHOLE: [&str; 5] = ["list", "set", "dict", "tuple", "frozenset"];

const FOLDS: [&str; 7] = ["sum", "any", "all", "sorted", "min", "max", "pow"];

impl Reader<'_> {
    pub(crate) fn generated(&mut self, stmt: &Stmt) -> Option<Stmt> {
        let value = match &stmt.kind {
            StmtKind::Assign(targets, value) if targets.len() == 1 => {
                let is_name = self.exprs[targets[0]].name().is_some();
                if !is_name && self.has_star(*value) {
                    return None;
                }
                *value
            }
            StmtKind::Annotated { value: Some(value), .. } => *value,
            _ => return None,
        };
        let is_reader = match &self.exprs[value].kind {
            ExprKind::Many { how: Many::Each, .. } => true,
            ExprKind::Call(call) => self.is_reader(call),
            _ => false,
        };
        (is_reader && self.is_inside).then(|| self.as_generator(value, stmt.span))
    }

    pub(crate) fn opened(&mut self, call: &mut Call) {
        let count = call.args.len().saturating_sub(1);
        let takes = match &self.exprs[call.callee].kind {
            ExprKind::Name(name) | ExprKind::Attribute(_, name) => &**name,
            _ => return,
        };
        let is_over = ["map", "filter"].contains(&takes) && count > 0;
        let is_sorting = ["sorted", "min", "max", "sort"].contains(&takes);
        if let Some(func) = call.args.first_mut().filter(|_| is_over) {
            *func = self.called_later(*func, count);
        }
        for word in call.keywords.iter_mut().filter(|_| is_sorting) {
            if word.name.as_deref() == Some("key") {
                word.value = self.called_later(word.value, 1);
            }
        }
    }

    fn called_later(&mut self, func: ExprId, count: usize) -> ExprId {
        let is_folding = self.exprs[func].name().is_some_and(|name| FOLDS.contains(&&**name));
        if !is_folding {
            return func;
        }
        let span = self.exprs[func].span;
        let params: Vec<Param> = (0..count).map(|at| self.param_for(at, func)).collect();
        let args =
            params.iter().map(|param| self.exprs.add(ExprKind::Name(param.name.clone()), span)).collect();
        let value = self.exprs.add(ExprKind::Call(Call { callee: func, args, keywords: Vec::new() }), span);
        self.exprs.add(arrow(params, value, span), span)
    }

    pub(crate) fn steps_later(&mut self, call: &Call, whole: Span) {
        let takes_all = match &self.exprs[call.callee].kind {
            ExprKind::Name(name) => {
                let is_builtin = [&READERS[..], &FOLDS, &WHOLE].concat().contains(&&**name);
                is_builtin && !self.imported.is_defined(name)
            }
            ExprKind::Attribute(_, name) => matches!(&**name, "join" | "fromkeys"),
            _ => true,
        };
        let given = call.args.iter().copied().chain(call.keywords.iter().map(|word| word.value));
        for arg in given.filter(|_| !takes_all).collect::<Vec<_>>() {
            let steps = match &self.exprs[arg].kind {
                ExprKind::Many { how: Many::Each, over, .. } => over.iter().all(|one| !one.is_async),
                ExprKind::Call(call) => self.is_reader(call),
                _ => false,
            };
            if !steps {
                continue;
            }
            let copy = self.exprs.add(self.exprs[arg].kind.clone(), self.exprs[arg].span);
            let made = self.as_generator(copy, whole);
            let call = self.exprs.swap(copy, ExprKind::Ellipsis);
            if let (StmtKind::Function(decl), ExprKind::Call(call)) = (made.kind, call) {
                self.exprs.made_later(arg, Later { call, decl });
            }
        }
    }

    pub(crate) fn hoists(&mut self, call: &Call, whole: Span) {
        if !self.is_inside || self.nesting.hidden > 0 || !self.is_reader(call) {
            return;
        }
        for arg in &call.args {
            if matches!(&self.exprs[*arg].kind, ExprKind::Many { how: Many::Each, over, .. } if over.len() > 1)
            {
                let made = self.as_generator(*arg, whole);
                self.nesting.hoisted.push(made);
            }
        }
    }

    fn as_generator(&mut self, value: ExprId, whole: Span) -> Stmt {
        let span = self.exprs[value].span;
        let name = Name::from(format!("<genexpr>{}", span.start));
        let callee = self.exprs.add(ExprKind::Name(name.clone()), span);
        let outer = self.named_inside(span, whole);
        let made = self.exprs.swap(value, ExprKind::Ellipsis);
        let mut given = Vec::new();
        let (made, over) = match made {
            ExprKind::Many { made, mut over, .. } => {
                if let Some(first) = over.first_mut() {
                    first.items = self.lent(first.items, &mut given);
                }
                (made, over)
            }
            other => {
                let whole = self.exprs.add(other, span);
                let items = self.lent(whole, &mut given);
                let item = Name::from("$item");
                let target = self.exprs.add(ExprKind::Name(item.clone()), span);
                let read = self.exprs.add(ExprKind::Name(item), span);
                (read, vec![Over { target, items, tests: Vec::new(), is_async: false }])
            }
        };
        let params = given.iter().enumerate().map(|(at, id)| self.param_for(at, *id)).collect();
        self.exprs.swap(value, ExprKind::Call(Call { callee, args: given, keywords: Vec::new() }));
        let mut body = self.looped(made, over, span);
        if !outer.is_empty() {
            body.insert(0, Stmt { kind: StmtKind::Nonlocal(outer), span: span.at_start() });
        }
        let decl = Function {
            name,
            signature_end: span.at_start(),
            params,
            result: None,
            body,
            decorators: Vec::new(),
            vars: Vec::new(),
            is_async: false,
            gives_self: false,
        };
        Stmt { kind: StmtKind::Function(decl), span }
    }

    fn named_inside(&self, span: Span, whole: Span) -> Vec<Name> {
        let near = self.exprs.iter().rev().take_while(|one| one.span.end > whole.start);
        let inside: Vec<&Expr> =
            near.filter(|one| span.start <= one.span.start && one.span.end <= span.end).collect();
        let hides = |one: &Expr| {
            let holds = |by: &&Expr| by.span.start <= one.span.start && one.span.end <= by.span.end;
            inside.iter().any(|by| matches!(by.kind, ExprKind::Lambda(_)) && holds(by))
        };
        let mut names = Vec::new();
        for one in inside.iter().filter(|one| !hides(one)) {
            if let ExprKind::Named(target, _) = one.kind
                && let Some(name) = self.exprs[target].name()
                && !names.contains(name)
            {
                names.push(name.clone());
            }
        }
        names
    }

    pub(crate) fn apart(&mut self, stmt: Stmt, out: &mut Vec<Stmt>) {
        let StmtKind::Assign(targets, value) = &stmt.kind else {
            return out.push(stmt);
        };
        let (value, span) = (*value, stmt.span);
        let names: Option<Vec<ExprId>> = targets
            .iter()
            .map(|id| matches!(self.exprs[*id].kind, ExprKind::Name(_)).then_some(*id))
            .collect();
        match (targets.as_slice(), names.as_deref()) {
            ([only], None) => {
                for (target, value) in self.paired(*only, value).unwrap_or(vec![(*only, value)]) {
                    out.push(Stmt { kind: StmtKind::Assign(vec![target], value), span });
                }
            }
            (_, Some([first, rest @ ..])) if !rest.is_empty() => {
                out.push(Stmt { kind: StmtKind::Assign(vec![*first], value), span });
                let kind = match &self.exprs[value].kind {
                    literal @ ExprKind::Literal(_) => literal.clone(),
                    _ => self.exprs[*first].kind.clone(),
                };
                for target in rest {
                    let value = self.exprs.add(kind.clone(), self.exprs[value].span);
                    out.push(Stmt { kind: StmtKind::Assign(vec![*target], value), span });
                }
            }
            _ => out.push(stmt),
        }
    }

    fn paired(&self, target: ExprId, value: ExprId) -> Option<Vec<(ExprId, ExprId)>> {
        let sides = |id: ExprId| match &self.exprs[id].kind {
            ExprKind::Tuple(all) | ExprKind::List(all) => Some(all.clone()),
            _ => None,
        };
        match (sides(target), sides(value)) {
            (None, _) if matches!(self.exprs[target].kind, ExprKind::Name(_)) => Some(vec![(target, value)]),
            (Some(targets), Some(values)) if targets.len() == values.len() => {
                let pairs = targets.into_iter().zip(values);
                let pairs: Option<Vec<_>> = pairs.map(|(one, other)| self.paired(one, other)).collect();
                pairs.map(|all| all.concat()).filter(|all| all.iter().all(|(_, value)| self.is_apart(*value)))
            }
            _ => None,
        }
    }

    fn is_apart(&self, value: ExprId) -> bool {
        match &self.exprs[value].kind {
            ExprKind::Literal(_) => true,
            ExprKind::Unary(_, of) => self.is_apart(*of),
            ExprKind::Binary(_, left, right) => self.is_apart(*left) && self.is_apart(*right),
            ExprKind::List(all) | ExprKind::Tuple(all) | ExprKind::Set(all) => {
                all.iter().all(|one| self.is_apart(*one))
            }
            ExprKind::Dict(_) => true,
            _ => false,
        }
    }

    pub(crate) fn made_default(&mut self, value: ExprId, annotation: Option<ExprId>) -> ExprId {
        let span = self.exprs[value].span;
        let is_made = self.is_built(value);
        let is_function = matches!(self.exprs[value].kind, ExprKind::Name(_) | ExprKind::Lambda(_))
            && annotation.is_some_and(|id| self.is_callable(id));
        if !(is_made || is_function) || self.is_inside {
            return value;
        }
        let name = Name::from(format!("$default{}", span.start));
        let target = self.exprs.add(ExprKind::Name(name.clone()), span);
        let annotation = annotation.map(|id| match &self.exprs[id].kind {
            ExprKind::Subscript(of, inside) if matches!(&self.exprs[*of].kind, ExprKind::Name(name) if matches!(&**name, "own" | "inout")) => *inside,
            _ => id,
        });
        let kind = match annotation {
            Some(annotation) => StmtKind::Annotated { target, annotation, value: Some(value) },
            None => StmtKind::Assign(vec![target], value),
        };
        self.defaults.push(Stmt { kind, span });
        self.exprs.add(ExprKind::Name(name), span)
    }

    fn is_built(&self, value: ExprId) -> bool {
        match &self.exprs[value].kind {
            ExprKind::Binary(_, left, right) => self.is_built(*left) || self.is_built(*right),
            ExprKind::Unary(_, of) => self.is_built(*of),
            ExprKind::Literal(value) => matches!(value, Literal::Bytes(_)),
            ExprKind::Attribute(..)
            | ExprKind::Call(_)
            | ExprKind::Subscript(..)
            | ExprKind::List(_)
            | ExprKind::Dict(_)
            | ExprKind::Set(_)
            | ExprKind::Text(_)
            | ExprKind::Many { .. } => true,
            ExprKind::Tuple(all) => !all.is_empty(),
            _ => false,
        }
    }

    fn is_callable(&self, annotation: ExprId) -> bool {
        match &self.exprs[annotation].kind {
            ExprKind::Name(name) => &**name == "Callable",
            ExprKind::Binary(Binary::BitOr, one, other) => self.is_callable(*one) || self.is_callable(*other),
            ExprKind::Subscript(of, inside) => match self.exprs[*of].name() {
                Some(name) if matches!(&**name, "own" | "inout") => self.is_callable(*inside),
                _ => self.is_callable(*of),
            },
            _ => false,
        }
    }

    fn is_reader(&self, call: &Call) -> bool {
        matches!(&self.exprs[call.callee].kind, ExprKind::Name(name)
            if READERS.contains(&&**name) && !self.imported.is_defined(name))
            && call.keywords.iter().all(|word| word.name.is_some())
    }

    fn is_range(&self, call: &Call) -> bool {
        self.exprs[call.callee].name().is_some_and(|name| &**name == "range")
    }

    fn has_star(&self, value: ExprId) -> bool {
        matches!(&self.exprs[value].kind, ExprKind::Call(call)
            if call.args.iter().any(|arg| matches!(self.exprs[*arg].kind, ExprKind::Star(_))))
    }

    fn param_for(&self, at: usize, id: ExprId) -> Param {
        Param {
            name: Name::from(format!("${at}")),
            span: self.exprs[id].span,
            passing: Passing::Position,
            annotation: None,
            default: None,
        }
    }

    fn lent(&mut self, items: ExprId, given: &mut Vec<ExprId>) -> ExprId {
        let span = self.exprs[items].span;
        if let ExprKind::Star(of) = self.exprs[items].kind {
            let of = self.given(of, given);
            return self.exprs.add(ExprKind::Star(of), span);
        }
        let inner = match &self.exprs[items].kind {
            ExprKind::Call(call) if self.is_reader(call) || self.is_range(call) => Some(call.clone()),
            ExprKind::Lambda(_) | ExprKind::Literal(_) | ExprKind::Many { how: Many::Each, .. } => {
                return items;
            }
            _ => None,
        };
        if let Some(call) = inner {
            let call = self.call_lent(&call, given);
            return self.exprs.add(ExprKind::Call(call), span);
        }
        if let Some((of, name)) = self.view(items) {
            let place = self.exprs[of].span;
            let of = self.given(of, given);
            let callee = self.exprs.add(ExprKind::Attribute(of, name), place);
            let call = Call { callee, args: Vec::new(), keywords: Vec::new() };
            return self.exprs.add(ExprKind::Call(call), span);
        }
        self.given(items, given)
    }

    fn call_lent(&mut self, call: &Call, given: &mut Vec<ExprId>) -> Call {
        let kept = matches!(&self.exprs[call.callee].kind,
            ExprKind::Name(name) if matches!((&**name, call.args.len()), ("map" | "filter", _) | ("iter", 2)));
        let mut args = Vec::new();
        for (at, arg) in call.args.iter().enumerate() {
            args.push(if kept && at == 0 { *arg } else { self.lent(*arg, given) });
        }
        let mut keywords = Vec::new();
        for mut word in call.keywords.iter().cloned() {
            word.value = self.lent(word.value, given);
            keywords.push(word);
        }
        Call { callee: call.callee, args, keywords }
    }

    fn view(&self, items: ExprId) -> Option<(ExprId, Name)> {
        let ExprKind::Call(call) = &self.exprs[items].kind else { return None };
        match &self.exprs[call.callee].kind {
            ExprKind::Attribute(of, name) if matches!(&**name, "items" | "keys" | "values") => {
                (call.args.is_empty() && call.keywords.is_empty()).then(|| (*of, name.clone()))
            }
            _ => None,
        }
    }

    fn given(&mut self, value: ExprId, given: &mut Vec<ExprId>) -> ExprId {
        let span = self.exprs[value].span;
        given.push(value);
        let name = Name::from(format!("${}", given.len() - 1));
        self.exprs.add(ExprKind::Name(name), span)
    }

    fn looped(&mut self, made: ExprId, over: Vec<Over>, span: Span) -> Vec<Stmt> {
        let gives = self.exprs.add(ExprKind::Yield(Some(made)), span);
        let mut body = vec![Stmt { kind: StmtKind::Expr(gives), span }];
        for one in over.into_iter().rev() {
            for test in one.tests.into_iter().rev() {
                body = vec![Stmt { kind: StmtKind::If { test, then: body, other: Vec::new() }, span }];
            }
            let kind = StmtKind::For {
                target: one.target,
                items: one.items,
                inside: Loop { body, other: Vec::new() },
                is_async: one.is_async,
            };
            body = vec![Stmt { kind, span }];
        }
        body
    }
}
