use std::fmt::Write;

use mir::types::syntax::diagnostics::APART;
use mir::types::syntax::{Literal, Passing};
use mir::types::{FuncId, ParamType, Start, Type};

use crate::emit::Out;
use crate::glue::Glue;

fn started(out: &Out) -> String {
    out.unit.program.starts.map_or(String::new(), |starts| {
        format!(
            "  %failed = call i1 {}()\n  store i1 %failed, ptr %skips\n  br i1 %failed, label %over, label %runs\nruns:\n",
            out.symbol(starts)
        )
    })
}

fn ended(out: &mut Out) -> String {
    let mut code = String::new();
    for (at, is_emptied) in &out.unit.program.ends.order {
        let (value, mark) = (&out.unit.program.values[*at], out.values[*at].clone());
        if (out.unit.program.starts.is_some() || value.start.is_some())
            && (value.changes || value.start.is_none())
            && out.kinds.classes.needs_drop(&value.kind)
        {
            let glue = out.glue(Glue::Drop, &value.kind);
            let held = out.kinds.held(&value.kind);
            let ends = if *is_emptied && value.kind.members().contains(&Type::None) {
                format!(
                    "  %last{at} = alloca {held}\n  %held{at} = load {held}, ptr @value.{mark}\n  store {held} %held{at}, ptr %last{at}\n  store i64 {}, ptr @value.{mark}\n  call void {glue}(ptr %last{at})\n",
                    out.kinds.number(&Type::None)
                )
            } else {
                format!("  call void {glue}(ptr @value.{mark})\n")
            };
            if value.start.is_some() {
                code.push_str(&ends);
                continue;
            }
            let _ = write!(
                code,
                "  %is{at} = load i1, ptr @made.{mark}\n  br i1 %is{at}, label %ends{at}, label %kept{at}\nends{at}:\n{ends}  br label %kept{at}\nkept{at}:\n"
            );
        }
    }
    code
}

pub(crate) fn main(out: &mut Out, name: &str) -> String {
    out.declare("tt_start", "void @tt_start(ptr, i32, ptr)");
    out.declare("tt_finish", "i32 @tt_finish(ptr, i32)");
    let starts = started(out);
    let entry = out.unit.program.entry.map(|entry| format!("  %ran = call i1 {}()\n", out.symbol(entry)));
    let runs = entry.map_or(String::new(), |entry| format!("{entry}  store i1 %ran, ptr %raised\n"));
    let raised = if starts.is_empty() && runs.is_empty() { "false" } else { "true" };
    let fine = if runs.is_empty() { "  store i1 false, ptr %raised\n" } else { "" };
    let ends = ended(out);
    out.declare("tt_take", "void @tt_take(ptr, ptr)");
    out.declare("tt_tell", "i32 @tt_tell(ptr, i1 zeroext)");
    let lasts = out.unit.program.runs_last.map(|last| format!("  call i1 {}()\n", out.symbol(last)));
    let lasts = lasts.unwrap_or_default();
    let skips = if out.unit.program.ends.reads { "%is_skipped" } else { "false" };
    let says = out.symbol(out.unit.program.fails.last_words);
    format!(
        "define i32 @{name}(i32 %n, ptr %args) {{\n  %raised = alloca i1\n  %skips = alloca i1\n  %error = alloca {{ ptr, ptr }}\n  store i1 {raised}, ptr %raised\n  store i1 false, ptr %skips\n  call void @tt_start(ptr @tt_state, i32 %n, ptr %args)\n{starts}{fine}{runs}  br label %over\nover:\n  %left = load i1, ptr %raised\n  br i1 %left, label %tells, label %told\ntells:\n  call void @tt_take(ptr @tt_state, ptr %error)\n  call i1 {says}(ptr %error)\n  %last = load {{ ptr, ptr }}, ptr %error\n  store {{ ptr, ptr }} %last, ptr getelementptr (i8, ptr @tt_state, i64 8)\n  br label %told\ntold:\n  %code = call i32 @tt_tell(ptr @tt_state, i1 zeroext %left)\n{lasts}  %is_skipped = load i1, ptr %skips\n  br i1 {skips}, label %over_all, label %ends\nends:\n{ends}  br label %over_all\nover_all:\n  %whole = call i32 @tt_finish(ptr @tt_state, i32 %code)\n  ret i32 %whole\n}}\n"
    )
}

fn number(of: &Type) -> Option<u8> {
    match of {
        Type::None => Some(0),
        Type::Int => Some(1),
        Type::Float => Some(2),
        Type::Bool => Some(3),
        Type::Str => Some(4),
        _ => None,
    }
}

const PARAM: &str = "{ ptr, i64, i64, i64, i64, { ptr, i64 } }";
const FUNCTION: &str = "{ ptr, i64, ptr, ptr, i64, i64 }";
const VALUE: &str = "{ ptr, i64, i64, { ptr, i64 } }";

fn slot(out: &mut Out, value: &Literal) -> String {
    match value {
        Literal::Str(text) => format!("{{ ptr {}, i64 {} }}", out.texts.block(text), text.len()),
        Literal::Int(n) => format!("{{ ptr null, i64 {n} }}"),
        Literal::Bool(b) => format!("{{ ptr null, i64 {} }}", u8::from(*b)),
        Literal::Float(x) => format!("{{ ptr null, i64 {} }}", x.to_bits()),
        Literal::None | Literal::HugeInt | Literal::Bytes(_) => "{ ptr null, i64 0 }".to_owned(),
    }
}

fn param(out: &mut Out, param: &ParamType) -> String {
    let passing = match param.passing {
        Passing::Position => 0,
        Passing::Either => 1,
        _ => 2,
    };
    let start = match &param.default {
        Some(Start::Literal(value)) => slot(out, value),
        _ => "{ ptr null, i64 0 }".to_owned(),
    };
    format!(
        "{PARAM} {{ ptr {}, i64 {}, i64 {}, i64 {passing}, i64 {}, {{ ptr, i64 }} {start} }}",
        out.texts.name(&param.name),
        param.name.len(),
        number(&param.kind).unwrap_or(0),
        u8::from(param.default.is_some())
    )
}

fn shim(out: &Out, id: FuncId) -> String {
    let signature = out.signature(id);
    let mut code = format!("define internal zeroext i1 @shim{}(ptr %args, ptr %into) {{\n", id.0);
    let mut given = Vec::new();
    for (at, param) in signature.params.iter().enumerate() {
        let offset = if param.kind == Type::Str { at * 2 } else { at * 2 + 1 };
        let _ = writeln!(code, "  %a{at} = getelementptr i64, ptr %args, i64 {offset}");
        if matches!(param.kind, Type::Bool | Type::None) {
            let _ = writeln!(code, "  %w{at} = load i64, ptr %a{at}\n  %v{at} = trunc i64 %w{at} to i1");
        } else {
            let _ = writeln!(code, "  %v{at} = load {}, ptr %a{at}", out.kinds.held(&param.kind));
        }
        given.push(format!("{} %v{at}", out.kinds.held(&param.kind)));
    }
    let whole = out.kinds.answer(&signature.result, false);
    let _ = writeln!(code, "  %r = call {whole} {}({})", out.symbol(id), given.join(", "));
    let into = "  %to = getelementptr i64, ptr %into, i64 1\n";
    let taken = format!("  %raised = extractvalue {whole} %r, 0\n  %value = extractvalue {whole} %r, 1\n");
    match signature.result {
        Type::None => code.push_str("  ret i1 %r\n}\n"),
        Type::Str => {
            let _ = writeln!(code, "{taken}  store {{ ptr, i64 }} %value, ptr %into\n  ret i1 %raised\n}}");
        }
        Type::Bool => {
            let wide = "  %wide = zext i1 %value to i64\n  store i64 %wide, ptr %to\n";
            let _ = writeln!(code, "{taken}{into}{wide}  ret i1 %raised\n}}");
        }
        _ => {
            let of = out.kinds.held(&signature.result);
            let _ = writeln!(code, "{taken}{into}  store {of} %value, ptr %to\n  ret i1 %raised\n}}");
        }
    }
    code
}

fn table(out: &mut Out, name: &str, of: &str, rows: &[String]) {
    let _ =
        writeln!(out.constants, "@{name} = internal constant [{} x {of}] [{}]", rows.len(), rows.join(", "));
}

pub(crate) fn module(out: &mut Out, name: &str) -> String {
    let mut code = String::new();
    let mut functions = Vec::new();
    for id in out.unit.program.offered.functions.clone() {
        code.push_str(&shim(out, id));
        let signature = out.signature(id);
        let rows: Vec<String> = signature.params.iter().map(|p| param(out, p)).collect();
        table(out, &format!("params{}", id.0), PARAM, &rows);
        functions.push(format!(
            "{FUNCTION} {{ ptr {}, i64 {}, ptr @shim{}, ptr @params{}, i64 {}, i64 {} }}",
            out.texts.name(&signature.name),
            signature.name.len(),
            id.0,
            id.0,
            rows.len(),
            number(&signature.result).unwrap_or(0)
        ));
    }
    let calls = out.unit.program.offered.calls;
    for id in calls.into_iter().flatten() {
        code.push_str(&shim(out, id));
    }
    let shims =
        calls.map(|id| id.map_or("ptr null".to_owned(), |id| format!("ptr @shim{}", id.0))).join(", ");
    let slots = ["ptr"; 8].join(", ");
    table(out, "functions", FUNCTION, &functions);
    let mut values = Vec::new();
    let program = out.unit.program;
    for value in program
        .values
        .iter()
        .filter(|v| !v.changes && !v.is_library && !v.name.starts_with('_') && !v.name.contains(['$', APART]))
    {
        let (Some(start), Some(of)) = (&value.start, number(&value.kind)) else {
            continue;
        };
        let start = slot(out, start);
        let text = out.texts.name(&value.name);
        let long = value.name.len();
        values.push(format!("{VALUE} {{ ptr {text}, i64 {long}, i64 {of}, {{ ptr, i64 }} {start} }}"));
    }
    table(out, "values", VALUE, &values);
    let text = out.texts.name(name);
    let starts = program.starts.map_or("null".to_owned(), |starts| out.symbol(starts));
    let _ = writeln!(
        out.constants,
        "@module = internal constant {{ ptr, i64, ptr, i64, ptr, i64, ptr, {slots} }} {{ ptr {text}, i64 {}, ptr @functions, i64 {}, ptr @values, i64 {}, ptr {starts}, {shims} }}",
        name.len(),
        functions.len(),
        values.len()
    );
    out.declare("tt_module", "ptr @tt_module(ptr, ptr)");
    let _ = writeln!(
        code,
        "define ptr @PyInit_{name}() {{\n  %m = call ptr @tt_module(ptr @tt_state, ptr @module)\n  ret ptr %m\n}}"
    );
    code
}
