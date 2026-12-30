use mir::types::Type;
use mir::{BlockId, Operand};

use crate::emit::Out;
use crate::func::FuncOut;
use crate::glue::Glue;

const SLOT: &str = "@thrown = internal global [3 x i64] zeroinitializer\n";

const FRAMES: &str = "declare token @llvm.coro.id(i32, ptr, ptr, ptr)
declare i1 @llvm.coro.alloc(token)
declare i64 @llvm.coro.size.i64()
declare ptr @llvm.coro.begin(token, ptr)
declare i8 @llvm.coro.suspend(token, i1)
declare ptr @llvm.coro.free(token, ptr)
declare i1 @llvm.coro.end(ptr, i1, token)
declare void @llvm.coro.resume(ptr)
declare void @llvm.coro.destroy(ptr)
declare ptr @llvm.coro.promise(ptr, i32, i1)
declare void @tt_set_aside(ptr, ptr)
declare void @tt_put_back(ptr, ptr)
define internal { i1, i1 } @step_frame(ptr %frame) alwaysinline {
  %p = call ptr @llvm.coro.promise(ptr %frame, i32 16, i1 false)
  %s = load i64, ptr %p
  %e = and i64 %s, 1
  %ended = icmp ne i64 %e, 0
  br i1 %ended, label %out, label %go
go:
  call void @llvm.coro.resume(ptr %frame)
  %t = load i64, ptr %p
  %d = and i64 %t, 1
  %more = icmp eq i64 %d, 0
  %b = and i64 %t, 2
  %bad = icmp ne i64 %b, 0
  br label %out
out:
  %m = phi i1 [ false, %0 ], [ %more, %go ]
  %r = phi i1 [ false, %0 ], [ %bad, %go ]
  %one = insertvalue { i1, i1 } undef, i1 %m, 0
  %two = insertvalue { i1, i1 } %one, i1 %r, 1
  ret { i1, i1 } %two
}
define internal void @finish_frame(ptr %frame) {
  %saved = alloca [40 x i64]
  %p = call ptr @llvm.coro.promise(ptr %frame, i32 16, i1 false)
  %s = load i64, ptr %p
  %e = and i64 %s, 1
  %ended = icmp ne i64 %e, 0
  br i1 %ended, label %out, label %go
go:
  call void @tt_set_aside(ptr @tt_state, ptr %saved)
  %closing = or i64 %s, 4
  store i64 %closing, ptr %p
  call void @llvm.coro.resume(ptr %frame)
  %t = load i64, ptr %p
  %u = and i64 %t, 1
  %over = icmp ne i64 %u, 0
  br i1 %over, label %done, label %more
more:
  %left = or i64 %t, 36
  store i64 %left, ptr %p
  call void @llvm.coro.resume(ptr %frame)
  br label %done
done:
  call void @tt_put_back(ptr @tt_state, ptr %saved)
  br label %out
out:
  ret void
}
";

const ENDED: u8 = 1;
const RAISED: u8 = 2;
const CLOSING: u8 = 4;
const GIVEN: u8 = 8;
const ANSWERED: u8 = 16;
const LEFT: u8 = 32;

impl Out<'_> {
    pub(crate) fn frames(&self) -> String {
        let has_frames = self.kinds.classes.0.iter().any(|class| class.is_iterator);
        format!("{SLOT}{}", if has_frames { FRAMES } else { "" })
    }
}

impl FuncOut<'_, '_> {
    fn promise(&self) -> String {
        let gives = self.body.gives.as_ref().map_or(String::new(), |gives| self.out.kinds.held(gives));
        format!("{{ i64, {gives}, {} }}", self.out.kinds.held(&self.body.result))
    }

    pub(crate) fn frame(&mut self) {
        let lines = [
            &format!("%promise = alloca {}, align 16", self.promise()),
            "%id = call token @llvm.coro.id(i32 16, ptr %promise, ptr null, ptr null)",
            "%need = call i1 @llvm.coro.alloc(token %id)",
            "br i1 %need, label %alloc, label %begin\nalloc:",
            "%size = call i64 @llvm.coro.size.i64()",
            "%room = call ptr @tt_alloc(ptr @tt_state, i64 %size)",
            "br label %begin\nbegin:",
            "%at = phi ptr [ null, %0 ], [ %room, %alloc ]",
            "%frame = call ptr @llvm.coro.begin(token %id, ptr %at)",
            "store i64 0, ptr %promise",
            "store ptr %frame, ptr %out",
        ];
        lines.into_iter().for_each(|line| self.add(line));
    }

    fn part(&mut self, at: usize) -> String {
        let of = self.promise();
        self.line(&format!("getelementptr {of}, ptr %promise, i32 0, i32 {at}"))
    }

    pub(crate) fn yielded(&mut self, value: Option<&Operand>, (next, unwind): (BlockId, BlockId)) {
        let gives = self.body.gives.clone().unwrap_or(Type::None);
        let drops = value.is_some() && self.out.kinds.classes.needs_drop(&gives);
        if let Some(value) = value {
            let part = self.part(1);
            self.put(value, &part, &gives);
            self.add(&format!("store i64 {GIVEN}, ptr %promise"));
        }
        let made = self.line("call i8 @llvm.coro.suspend(token none, i1 false)");
        let name = made.trim_start_matches('%').to_owned();
        self.add(&format!(
            "switch i8 {made}, label %suspend [ i8 0, label %r{name} i8 1, label %gone ]\nr{name}:"
        ));
        if drops {
            let part = self.part(1);
            self.drop_marked(GIVEN, &part, &gives);
        }
        let state = self.line("load i64, ptr %promise");
        let how = self.line(&format!("and i64 {state}, {}", CLOSING | LEFT));
        self.add("store i64 0, ptr %promise");
        let (next, unwind, left) = (next.0, unwind.0, mir::LEFT.0);
        self.add(&format!(
            "switch i64 {how}, label %b{left} [ i64 0, label %b{next} i64 {CLOSING}, label %b{unwind} ]"
        ));
    }

    pub(crate) fn closes_frame(&mut self, frame: &str) {
        let promise = self.line(&format!("call ptr @llvm.coro.promise(ptr {frame}, i32 16, i1 false)"));
        let state = self.line(&format!("load i64, ptr {promise}"));
        let closing = self.line(&format!("or i64 {state}, {CLOSING}"));
        self.add(&format!("store i64 {closing}, ptr {promise}"));
    }

    pub(crate) fn step_frame(&mut self, frame: &str, unwind: BlockId) -> (String, String) {
        if self.out.deep_frames {
            let full = self.is_full();
            let name = full.trim_start_matches('%').to_owned();
            self.add(&format!("br i1 {full}, label %f{name}, label %s{name}\nf{name}:"));
            let fails = self.out.symbol(self.out.unit.program.fails.too_deep);
            self.line(&format!("call i1 {fails}()"));
            self.add(&format!("br label %b{}\ns{name}:", unwind.0));
        }
        let made = self.line(&format!("call {{ i1, i1 }} @step_frame(ptr {frame})"));
        let more = self.line(&format!("extractvalue {{ i1, i1 }} {made}, 0"));
        (more, self.line(&format!("extractvalue {{ i1, i1 }} {made}, 1")))
    }

    fn has(&mut self, state: &str, bit: u8) -> String {
        let made = self.line(&format!("and i64 {state}, {bit}"));
        self.line(&format!("icmp ne i64 {made}, 0"))
    }

    fn drop_marked(&mut self, bit: u8, part: &str, of: &Type) {
        let state = self.line("load i64, ptr %promise");
        let is_held = self.has(&state, bit);
        let name = is_held.trim_start_matches('%').to_owned();
        self.add(&format!("br i1 {is_held}, label %d{name}, label %k{name}\nd{name}:"));
        let glue = self.out.glue(Glue::Drop, of);
        self.add(&format!("call void {glue}(ptr {part})"));
        self.add(&format!("br label %k{name}\nk{name}:"));
    }

    pub(crate) fn frame_answers(&mut self, raised: bool) {
        let mut state = ENDED;
        if raised {
            state |= RAISED;
        } else if let Some(answer) = self.body.answer {
            let part = self.part(2);
            let result = self.body.result.clone();
            self.moved(&part, &format!("%l{}", answer.0), &result);
            state |= ANSWERED;
        }
        self.add(&format!("store i64 {state}, ptr %promise"));
        self.add("br label %final");
    }

    pub(crate) fn frame_ends(&mut self) {
        self.code.push_str("final:\n");
        self.add("%last = call i8 @llvm.coro.suspend(token none, i1 true)");
        self.add("switch i8 %last, label %suspend [ i8 0, label %never i8 1, label %gone ]\nnever:");
        self.add("unreachable\ngone:");
        let result = self.body.result.clone();
        if self.out.kinds.classes.needs_drop(&result) {
            let part = self.part(2);
            self.drop_marked(ANSWERED, &part, &result);
        }
        self.add("%left = call ptr @llvm.coro.free(token %id, ptr %frame)");
        self.add("call void @tt_free(ptr @tt_state, ptr %left)");
        self.add("br label %suspend\nsuspend:");
        self.add("%over = call i1 @llvm.coro.end(ptr %frame, i1 false, token none)");
        self.add("ret i1 false");
    }

    pub(crate) fn raw_frame(
        &mut self,
        (how, of): (&str, &Type),
        given: &[&str],
        result: &Type,
        answer: Option<&str>,
    ) {
        let [frame] = given else {
            return;
        };
        match how {
            "finish" => self.add(&format!("call void @finish_frame(ptr {frame})")),
            "end" => {
                self.add(&format!("call void @finish_frame(ptr {frame})"));
                self.add(&format!("call void @llvm.coro.destroy(ptr {frame})"));
            }
            _ => self.promised((how, of), frame, result, answer),
        }
    }

    fn promised(&mut self, (how, of): (&str, &Type), frame: &str, result: &Type, answer: Option<&str>) {
        let promise = self.line(&format!("call ptr @llvm.coro.promise(ptr {frame}, i32 16, i1 false)"));
        let state = self.line(&format!("load i64, ptr {promise}"));
        if let "has_answer" | "has_given" = how {
            let made = self.has(&state, if how == "has_given" { GIVEN } else { ANSWERED });
            return self.answered(&Type::Bool, answer, &made);
        }
        let (bit, at) = if how == "given" { (GIVEN, 1) } else { (ANSWERED, 2) };
        let left = self.line(&format!("and i64 {state}, {}", !i64::from(bit)));
        self.add(&format!("store i64 {left}, ptr {promise}"));
        let whole = format!("{{ i64, {}, {} }}", self.out.kinds.held(of), self.out.kinds.held(result));
        let part = self.line(&format!("getelementptr {whole}, ptr {promise}, i32 0, i32 {at}"));
        if let Some(answer) = answer {
            self.moved(answer, &part, result);
        }
    }
}
