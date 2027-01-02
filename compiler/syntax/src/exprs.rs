use ruff_python_ast as py;
use ruff_text_size::Ranged;

use crate::Reader;

use crate::tree::{
    Binary, Call, Compare, ExprId, ExprKind, Function, Keyword, Literal, Many, Name, Over, Piece, Shown,
    Stmt, StmtKind, Unary,
};

impl Reader<'_> {
    pub(crate) fn annotation(&mut self, expr: &py::Expr) -> ExprId {
        self.is_quoted = true;
        let made = self.expr(expr);
        self.is_quoted = false;
        made
    }

    fn quoted(&mut self, e: &py::ExprStringLiteral) -> Option<ExprId> {
        let [part] = e.value.as_slice() else {
            return None;
        };
        let parsed = ruff_python_parser::parse_string_annotation(self.text, part).ok()?;
        Some(self.expr(parsed.expr()))
    }

    fn subscript(&mut self, e: &py::ExprSubscript) -> ExprKind {
        let of = self.expr(&e.value);
        let before = self.is_quoted;
        self.is_quoted &= !matches!(self.exprs[of].name(), Some(name) if name.ends_with("Literal"));
        let at = self.expr(&e.slice);
        self.is_quoted = before;
        ExprKind::Subscript(of, at)
    }

    pub(crate) fn expr(&mut self, expr: &py::Expr) -> ExprId {
        if let (true, py::Expr::StringLiteral(text)) = (self.is_quoted, expr)
            && let Some(made) = self.quoted(text)
        {
            return made;
        }
        let span = self.span(expr);
        if let Some(name) = self.imported.own_name(expr, (span, self.is_inside)) {
            return self.exprs.add(ExprKind::Name(name), span);
        }
        let kind = match expr {
            py::Expr::Name(e) => ExprKind::Name(self.name(e.id.as_str())),
            py::Expr::BinOp(e) => ExprKind::Binary(binary(e.op), self.expr(&e.left), self.expr(&e.right)),
            py::Expr::UnaryOp(e) => self.unary(e),
            py::Expr::BoolOp(e) => self.bool_op(e),
            py::Expr::Compare(e) => self.compare(e),
            py::Expr::If(e) => ExprKind::Choice {
                test: self.expr(&e.test),
                then: self.expr(&e.body),
                other: self.expr(&e.orelse),
            },
            py::Expr::Call(e) => ExprKind::Call(self.call(e)),
            py::Expr::Attribute(e) => ExprKind::Attribute(self.expr(&e.value), self.name(e.attr.as_str())),
            py::Expr::Subscript(e) => self.subscript(e),
            py::Expr::StringLiteral(e) if self.is_half(e) => ExprKind::Half,
            other => literal(other).map_or_else(|| self.larger_expr(other), ExprKind::Literal),
        };
        self.exprs.add(kind, span)
    }

    pub(crate) fn exprs(&mut self, exprs: &[py::Expr]) -> Vec<ExprId> {
        exprs.iter().map(|e| self.expr(e)).collect()
    }

    fn larger_expr(&mut self, expr: &py::Expr) -> ExprKind {
        match expr {
            py::Expr::List(e) => ExprKind::List(self.exprs(&e.elts)),
            py::Expr::Tuple(e) => ExprKind::Tuple(self.exprs(&e.elts)),
            py::Expr::Set(e) => ExprKind::Set(self.exprs(&e.elts)),
            py::Expr::Dict(e) => self.dict(e),
            py::Expr::Starred(e) => ExprKind::Star(self.expr(&e.value)),
            py::Expr::Slice(e) => {
                ExprKind::Slice([&e.lower, &e.upper, &e.step].map(|p| p.as_ref().map(|p| self.expr(p))))
            }
            py::Expr::Lambda(e) => self.lambda(e),
            py::Expr::EllipsisLiteral(_) => ExprKind::Ellipsis,
            py::Expr::FString(e) => ExprKind::Text(self.pieces(&e.value)),
            _ => self.suspended(expr),
        }
    }

    fn dict(&mut self, e: &py::ExprDict) -> ExprKind {
        let mut items = Vec::new();
        for item in &e.items {
            items.push((item.key.as_ref().map(|k| self.expr(k)), self.expr(&item.value)));
        }
        ExprKind::Dict(items)
    }

    fn lambda(&mut self, e: &py::ExprLambda) -> ExprKind {
        let params = e.parameters.as_ref().map_or_else(Vec::new, |p| self.params(p));
        let span = self.span(&*e.body);
        self.nesting.hidden += 1;
        let value = self.expr(&e.body);
        self.nesting.hidden -= 1;
        arrow(params, value, span)
    }

    fn suspended(&mut self, expr: &py::Expr) -> ExprKind {
        match expr {
            py::Expr::Named(e) => ExprKind::Named(self.expr(&e.target), self.expr(&e.value)),
            py::Expr::Await(e) => ExprKind::Await(self.expr(&e.value)),
            py::Expr::Yield(e) => ExprKind::Yield(e.value.as_ref().map(|v| self.expr(v))),
            py::Expr::YieldFrom(e) => ExprKind::YieldFrom(self.expr(&e.value)),
            py::Expr::ListComp(e) => self.many(Many::List, (&e.elt, None), &e.generators),
            py::Expr::SetComp(e) => self.many(Many::Set, (&e.elt, None), &e.generators),
            py::Expr::Generator(e) => self.many(Many::Each, (&e.elt, None), &e.generators),
            py::Expr::DictComp(e) => match &e.key {
                Some(key) => self.many(Many::Dict, (key, Some(&e.value)), &e.generators),
                None => ExprKind::Other("`**` in a comprehension"),
            },
            _ => ExprKind::Other("this expression"),
        }
    }

    fn many(
        &mut self,
        how: Many,
        made: (&py::Expr, Option<&py::Expr>),
        over: &[py::Comprehension],
    ) -> ExprKind {
        let before = self.nesting.hidden;
        let mut loops = Vec::new();
        for one in over {
            let (target, items) = (self.expr(&one.target), self.expr(&one.iter));
            self.nesting.hidden = before + 1;
            loops.push(Over { target, items, tests: self.exprs(&one.ifs), is_async: one.is_async });
        }
        let value = made.1.map(|v| self.expr(v));
        let made = self.expr(made.0);
        self.nesting.hidden = before;
        ExprKind::Many { how, made, value, over: loops }
    }

    fn pieces(&mut self, value: &py::FStringValue) -> Vec<Piece> {
        let mut found = Vec::new();
        for part in value {
            match part {
                py::FStringPartRef::Literal(text) => found.push(Piece::Text(Name::from(&*text.value))),
                py::FStringPartRef::FString(text) => found.extend(self.elements(&text.elements)),
            }
        }
        found
    }

    fn elements(&mut self, elements: &py::InterpolatedStringElements) -> Vec<Piece> {
        let mut found = Vec::new();
        for element in elements {
            found.push(match element {
                py::InterpolatedStringElement::Literal(text) => Piece::Text(Name::from(&*text.value)),
                py::InterpolatedStringElement::Interpolation(e) => self.interpolated(e),
            });
        }
        found
    }

    fn interpolated(&mut self, e: &py::InterpolatedElement) -> Piece {
        let shown = match e.conversion {
            py::ConversionFlag::None => Shown::Plain,
            py::ConversionFlag::Str => Shown::Str,
            py::ConversionFlag::Ascii => Shown::Ascii,
            py::ConversionFlag::Repr => Shown::Repr,
        };
        let value = self.expr(&e.expression);
        let before = e.debug_text.as_ref().map(|d| {
            let written = self.text.get(e.expression.range().to_std_range()).unwrap_or("");
            Name::from(format!("{}{written}{}", d.leading(), d.trailing()))
        });
        let shown = if before.is_some() && shown == Shown::Plain && e.format_spec.is_none() {
            Shown::Repr
        } else {
            shown
        };
        let spec = e.format_spec.as_ref().map_or_else(Vec::new, |spec| self.elements(&spec.elements));
        Piece::Value { value, shown, spec, before }
    }

    pub(crate) fn keywords(&mut self, keywords: &[py::Keyword]) -> Vec<Keyword> {
        let mut found = Vec::new();
        for k in keywords {
            let word = k.arg.as_ref().map(|name| {
                let (text, span) = (Literal::Str(self.name(name.as_str())), self.span(k));
                self.exprs.add(ExprKind::Literal(text), span)
            });
            found.push(Keyword {
                word,
                name: k.arg.as_ref().map(|name| self.name(name.as_str())),
                value: self.expr(&k.value),
                span: self.span(k),
            });
        }
        found
    }

    fn is_half(&self, e: &py::ExprStringLiteral) -> bool {
        let written = self.text.get(e.range().to_std_range()).unwrap_or("").to_lowercase();
        let named = ["\\ufffd", "\\u0000fffd", "\\n{replacement", "\u{fffd}"];
        e.value.to_str().contains('\u{fffd}') && !named.iter().any(|name| written.contains(name))
    }

    fn unary(&mut self, e: &py::ExprUnaryOp) -> ExprKind {
        let op = match e.op {
            py::UnaryOp::USub => Unary::Neg,
            py::UnaryOp::UAdd => Unary::Pos,
            py::UnaryOp::Invert => Unary::Invert,
            py::UnaryOp::Not => Unary::Not,
        };
        match (op, literal(&e.operand)) {
            (Unary::Neg, Some(Literal::HugeInt)) if is_least(&e.operand) => {
                ExprKind::Literal(Literal::Int(i64::MIN))
            }
            (Unary::Neg, Some(Literal::Int(n))) => ExprKind::Literal(Literal::Int(-n)),
            (Unary::Neg, Some(Literal::Float(x))) => ExprKind::Literal(Literal::Float(-x)),
            _ => ExprKind::Unary(op, self.expr(&e.operand)),
        }
    }

    fn bool_op(&mut self, e: &py::ExprBoolOp) -> ExprKind {
        let values = self.exprs(&e.values);
        match e.op {
            py::BoolOp::And => ExprKind::And(values),
            py::BoolOp::Or => ExprKind::Or(values),
        }
    }

    fn compare(&mut self, e: &py::ExprCompare) -> ExprKind {
        let operands: Vec<ExprId> = e.operands.iter().map(|o| self.expr(o)).collect();
        let Some((first, rest)) = operands.split_first() else {
            return ExprKind::Other("an empty comparison");
        };
        ExprKind::Compare(*first, e.ops.iter().map(|op| compare(*op)).zip(rest.iter().copied()).collect())
    }

    fn call(&mut self, e: &py::ExprCall) -> Call {
        let callee = self.expr(&e.func);
        let args = self.exprs(&e.arguments.args);
        let keywords = self.keywords(&e.arguments.keywords);
        let mut call = Call { callee, args, keywords };
        self.opened(&mut call);
        self.hoists(&call, self.span(e));
        self.steps_later(&call, self.span(e));
        call
    }
}

pub(crate) fn arrow(params: Vec<crate::Param>, value: ExprId, span: diagnostics::Span) -> ExprKind {
    ExprKind::Lambda(Box::new(Function {
        name: Name::from("<lambda>"),
        signature_end: span.at_start(),
        params,
        result: None,
        body: vec![Stmt { kind: StmtKind::Return(Some(value)), span }],
        decorators: Vec::new(),
        vars: Vec::new(),
        is_async: false,
        gives_self: false,
    }))
}

fn literal(expr: &py::Expr) -> Option<Literal> {
    match expr {
        py::Expr::NoneLiteral(_) => Some(Literal::None),
        py::Expr::BooleanLiteral(e) => Some(Literal::Bool(e.value)),
        py::Expr::StringLiteral(e) => Some(Literal::Str(Name::from(e.value.to_str()))),
        py::Expr::BytesLiteral(e) => Some(Literal::Bytes(e.value.bytes().collect::<Vec<u8>>().into())),
        py::Expr::NumberLiteral(e) => match &e.value {
            py::Number::Int(n) => Some(n.as_i64().map_or(Literal::HugeInt, Literal::Int)),
            py::Number::Float(x) => Some(Literal::Float(*x)),
            py::Number::Complex { .. } => None,
        },
        _ => None,
    }
}

fn is_least(expr: &py::Expr) -> bool {
    let py::Expr::NumberLiteral(e) = expr else {
        return false;
    };
    matches!(&e.value, py::Number::Int(n) if n.as_u64() == Some(i64::MIN.unsigned_abs()))
}

pub(crate) fn binary(op: py::Operator) -> Binary {
    match op {
        py::Operator::Add => Binary::Add,
        py::Operator::Sub => Binary::Sub,
        py::Operator::Mult => Binary::Mul,
        py::Operator::MatMult => Binary::MatMul,
        py::Operator::Div => Binary::Div,
        py::Operator::Mod => Binary::Mod,
        py::Operator::Pow => Binary::Pow,
        py::Operator::LShift => Binary::LeftShift,
        py::Operator::RShift => Binary::RightShift,
        py::Operator::BitOr => Binary::BitOr,
        py::Operator::BitXor => Binary::BitXor,
        py::Operator::BitAnd => Binary::BitAnd,
        py::Operator::FloorDiv => Binary::FloorDiv,
    }
}

fn compare(op: py::CmpOp) -> Compare {
    match op {
        py::CmpOp::Eq => Compare::Eq,
        py::CmpOp::NotEq => Compare::NotEq,
        py::CmpOp::Lt => Compare::Less,
        py::CmpOp::LtE => Compare::LessEq,
        py::CmpOp::Gt => Compare::More,
        py::CmpOp::GtE => Compare::MoreEq,
        py::CmpOp::Is => Compare::Is,
        py::CmpOp::IsNot => Compare::IsNot,
        py::CmpOp::In => Compare::In,
        py::CmpOp::NotIn => Compare::NotIn,
    }
}
