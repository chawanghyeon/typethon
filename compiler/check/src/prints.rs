use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Many, Name};
use types::{ExprId, ExprKind, LocalId, Stmt, StmtKind, Type};

use crate::Checked;
use crate::context::FnCx;
use crate::sources::wrapped;

struct Printing {
    between: Option<ExprId>,
    begun: Option<(LocalId, ExprId)>,
    is_first: bool,
    span: Span,
}

impl FnCx<'_, '_> {
    pub(crate) fn print(&mut self, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let made = self.all(&call.args, |cx, id| match cx.exprs[id].kind {
            Ast::Star(of) => cx.collected(Many::List, of, None, span),
            _ => {
                let value = cx.expr_shown(id)?;
                Ok(cx.args_shown(value, span)?.unwrap_or(value))
            }
        });
        let spreads = call.args.iter().map(|id| matches!(self.exprs[*id].kind, Ast::Star(_)));
        let values = made?.into_iter().zip(spreads).collect();
        let options = self.options(call, span)?;
        self.printed(values, options, span)
    }

    pub(crate) fn printed(
        &mut self,
        values: Vec<(ExprId, bool)>,
        options: Vec<(Name, ExprId)>,
        span: Span,
    ) -> Checked<ExprId> {
        let (values, spreads): (Vec<ExprId>, Vec<bool>) = values.into_iter().unzip();
        let mut kept = Vec::new();
        let mut reads = Vec::new();
        for value in values.into_iter().chain(options.iter().map(|(_, value)| *value)) {
            if self.is_read_in_place(value) {
                reads.push(value);
                continue;
            }
            let (local, read) = self.lent(value);
            kept.push((local, value));
            reads.push(read);
        }
        let named = reads.split_off(spreads.len());
        let read =
            |name: &str| options.iter().zip(&named).find(|((n, _), _)| **n == *name).map(|(_, read)| *read);
        let (between, end, flush) = (read("sep"), read("end"), read("flush"));
        let mut printing = Printing { between, begun: None, is_first: true, span };
        let mut writes = Vec::new();
        for (value, is_spread) in reads.into_iter().zip(spreads) {
            if is_spread {
                writes.push(self.each_written(value, &mut printing)?);
                continue;
            }
            writes.extend(self.parted(&printing)?);
            writes.push(self.written(value, span)?);
            printing = Printing { begun: None, is_first: false, ..printing };
        }
        writes.push(self.separator(end, "\n", span)?);
        if let Some(flush) = flush {
            let test = self.truth(flush)?;
            let done = self.library("flush_output", Vec::new(), span)?;
            let nothing = self.literal(&Literal::None, span)?;
            writes.push(self.add(ExprKind::Choice(test, done, nothing), Type::None, span));
        }
        let all = self.add(ExprKind::Then(writes), Type::None, span);
        Ok(self.after_all(kept, all, span))
    }

    fn is_read_in_place(&mut self, value: ExprId) -> bool {
        let is_given_once = match self.tree[value].kind {
            ExprKind::Global(at) => !self.world.is_given_again(at),
            ExprKind::Local(local) => !self.is_borrowed(local),
            _ => false,
        };
        is_given_once && !self.world.classes.is_shared(&self.of(value))
    }

    fn parted(&mut self, printing: &Printing) -> Checked<Option<ExprId>> {
        let span = printing.span;
        if printing.is_first {
            return Ok(None);
        }
        let mark = self.separator(printing.between, " ", span)?;
        let Some((_, begun)) = printing.begun else {
            return Ok(Some(mark));
        };
        let nothing = self.literal(&Literal::None, span)?;
        Ok(Some(self.add(ExprKind::Choice(begun, mark, nothing), Type::None, span)))
    }

    fn each_written(&mut self, list: ExprId, printing: &mut Printing) -> Checked<ExprId> {
        let span = printing.span;
        let mut body = Vec::new();
        if printing.is_first {
            let no = self.literal(&Literal::Bool(false), span)?;
            let begun = self.kept(no);
            body.push(StmtKind::Set(begun.0, no));
            *printing = Printing { begun: Some(begun), is_first: false, ..*printing };
        }
        let source = self.object_source(list, span)?;
        let step = self.step_of(source, span);
        let mut each: Vec<StmtKind> = self.parted(printing)?.map(StmtKind::Expr).into_iter().collect();
        each.push(StmtKind::Expr(self.written(step.only()?, span)?));
        if let Some((local, _)) = printing.begun {
            let yes = self.literal(&Literal::Bool(true), span)?;
            each.push(StmtKind::Set(local, yes));
        }
        body.extend(wrapped(step.around, each, span));
        let nothing = self.literal(&Literal::None, span)?;
        let body = body.into_iter().map(|kind| Stmt { kind, span }).collect();
        Ok(self.add(ExprKind::Block(body, nothing), Type::None, span))
    }

    fn separator(&mut self, given: Option<ExprId>, other: &str, span: Span) -> Checked<ExprId> {
        let value = match given {
            Some(value) => value,
            None => self.literal(&Literal::Str(Name::from(other)), span)?,
        };
        self.written(value, span)
    }

    fn written(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(value);
        if matches!(of, Type::Int | Type::Float | Type::Bool | Type::Str) {
            return self.library(&format!("write_{of}"), vec![value], span);
        }
        let text = self.shown_text(value, span)?;
        self.library("write_str", vec![text], span)
    }

    fn options(&mut self, call: &ast::Call, span: Span) -> Checked<Vec<(Name, ExprId)>> {
        let mut found: Vec<(Name, ExprId)> = Vec::new();
        for keyword in &call.keywords {
            let name = keyword.name.clone().unwrap_or(Name::from(""));
            let known = matches!(&*name, "sep" | "end" | "flush" | "file");
            if !known || found.iter().any(|(other, _)| *other == name) {
                let text = "`print` takes the keywords `sep`, `end`, `file`, `flush`, once each";
                return self.fail(Code::InvalidArguments, span, text);
            }
            if &*name == "file" {
                return self.unsupported("the `file` of `print`", span);
            }
            let made = self.expr(keyword.value)?;
            let of = self.tree[made].of.clone();
            if &*name != "flush" && of != Type::Str {
                let text = format!("`{name}` of `print` must be str, got {of}");
                return self.fail(Code::InvalidArgumentType, self.exprs[keyword.value].span, text);
            }
            found.push((name, made));
        }
        Ok(found)
    }
}
