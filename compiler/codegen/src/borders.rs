use std::fmt::Write;

use mir::types::syntax::diagnostics::small;
use mir::types::syntax::{Literal, Passing};
use mir::types::{FuncId, ParamType, Type};

use crate::emit::Out;
use crate::kinds::{answer, held};

pub(crate) fn main(out: &mut Out, name: &str) -> String {
    out.declare("tt_start", "void @tt_start(ptr)");
    out.declare("tt_finish", "i32 @tt_finish(ptr, i1 zeroext)");
    let mut code =
        format!("define i32 @{name}(i32 %n, ptr %args) {{\n  call void @tt_start(ptr @tt_state)\n");
    let raised = match out.unit.program.entry {
        Some(entry) => {
            let _ = writeln!(code, "  %raised = call i1 @f{}()", entry.0);
            "%raised"
        }
        None => "false",
    };
    let _ = writeln!(
        code,
        "  %code = call i32 @tt_finish(ptr @tt_state, i1 zeroext {raised})\n  ret i32 %code\n}}"
    );
    code
}

fn number(of: &Type) -> u8 {
    match of {
        Type::None | Type::Unknown => 0,
        Type::Int => 1,
        Type::Float => 2,
        Type::Bool => 3,
        Type::Str => 4,
    }
}

const PARAM: &str = "{ ptr, i64, i64, i64, i64, { ptr, i64 } }";
const FUNCTION: &str = "{ ptr, i64, ptr, ptr, i64, i64 }";
const VALUE: &str = "{ ptr, i64, i64, { ptr, i64 } }";

fn slot(out: &mut Out, value: &Literal) -> String {
    match value {
        Literal::Str(text) => format!("{{ ptr {}, i64 {} }}", out.texts.name(text), text.len()),
        Literal::Int(n) => format!("{{ ptr null, i64 {n} }}"),
        Literal::Bool(b) => format!("{{ ptr null, i64 {} }}", u8::from(*b)),
        Literal::Float(x) => format!("{{ ptr null, i64 {} }}", x.to_bits()),
        Literal::None | Literal::HugeInt => "{ ptr null, i64 0 }".to_owned(),
    }
}

fn param(out: &mut Out, param: &ParamType) -> String {
    let passing = match param.passing {
        Passing::Position => 0,
        Passing::Either => 1,
        Passing::Keyword => 2,
    };
    let start = param.default.as_ref().map_or("{ ptr null, i64 0 }".to_owned(), |value| slot(out, value));
    format!(
        "{PARAM} {{ ptr {}, i64 {}, i64 {}, i64 {passing}, i64 {}, {{ ptr, i64 }} {start} }}",
        out.texts.name(&param.name),
        param.name.len(),
        number(&param.kind),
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
            let _ = writeln!(code, "  %v{at} = load {}, ptr %a{at}", held(&param.kind));
        }
        given.push(format!("{} %v{at}", held(&param.kind)));
    }
    let whole = answer(&signature.result);
    let _ = writeln!(code, "  %r = call {whole} @f{}({})", id.0, given.join(", "));
    let into = "  %to = getelementptr i64, ptr %into, i64 1\n";
    let taken = format!("  %raised = extractvalue {whole} %r, 0\n  %value = extractvalue {whole} %r, 1\n");
    match signature.result {
        Type::None | Type::Unknown => code.push_str("  ret i1 %r\n}\n"),
        Type::Str => {
            let _ = writeln!(code, "{taken}  store {{ ptr, i64 }} %value, ptr %into\n  ret i1 %raised\n}}");
        }
        Type::Bool => {
            let wide = "  %wide = zext i1 %value to i64\n  store i64 %wide, ptr %to\n";
            let _ = writeln!(code, "{taken}{into}{wide}  ret i1 %raised\n}}");
        }
        Type::Int | Type::Float => {
            let of = held(&signature.result);
            let _ = writeln!(code, "{taken}{into}  store {of} %value, ptr %to\n  ret i1 %raised\n}}");
        }
    }
    code
}

fn exported(out: &Out) -> Vec<FuncId> {
    let ids = (0..out.unit.program.own).map(|at| FuncId(small(at)));
    ids.filter(|id| !out.signature(*id).name.starts_with('_')).collect()
}

fn table(out: &mut Out, name: &str, of: &str, rows: &[String]) {
    let _ =
        writeln!(out.constants, "@{name} = internal constant [{} x {of}] [{}]", rows.len(), rows.join(", "));
}

pub(crate) fn module(out: &mut Out, name: &str) -> String {
    let mut code = String::new();
    let mut functions = Vec::new();
    for id in exported(out) {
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
            number(&signature.result)
        ));
    }
    table(out, "functions", FUNCTION, &functions);
    let mut values = Vec::new();
    let program = out.unit.program;
    for value in program.values.iter().filter(|v| !v.changes && !v.name.starts_with('_')) {
        let start = slot(out, &value.start);
        let text = out.texts.name(&value.name);
        let (long, of) = (value.name.len(), number(&value.kind));
        values.push(format!("{VALUE} {{ ptr {text}, i64 {long}, i64 {of}, {{ ptr, i64 }} {start} }}"));
    }
    table(out, "values", VALUE, &values);
    let text = out.texts.name(name);
    let _ = writeln!(
        out.constants,
        "@module = internal constant {{ ptr, i64, ptr, i64, ptr, i64 }} {{ ptr {text}, i64 {}, ptr @functions, i64 {}, ptr @values, i64 {} }}",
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
