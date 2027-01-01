pub(crate) const TEXTS: &str =
    "define internal i1 @same_text({ ptr, i64 } %a, { ptr, i64 } %b) alwaysinline {
  %la = extractvalue { ptr, i64 } %a, 1
  %lb = extractvalue { ptr, i64 } %b, 1
  %long = icmp eq i64 %la, %lb
  br i1 %long, label %inside, label %done
inside:
  %ba = extractvalue { ptr, i64 } %a, 0
  %bb = extractvalue { ptr, i64 } %b, 0
  %one = icmp eq ptr %ba, %bb
  br i1 %one, label %done, label %read
read:
  %pa = getelementptr i8, ptr %ba, i64 16
  %pb = getelementptr i8, ptr %bb, i64 16
  %order = call i32 @bcmp(ptr %pa, ptr %pb, i64 %la)
  %same = icmp eq i32 %order, 0
  br label %done
done:
  %answer = phi i1 [ false, %0 ], [ true, %inside ], [ %same, %read ]
  ret i1 %answer
}
define internal i64 @text_order({ ptr, i64 } %a, { ptr, i64 } %b) alwaysinline {
  %la = extractvalue { ptr, i64 } %a, 1
  %lb = extractvalue { ptr, i64 } %b, 1
  %ba = extractvalue { ptr, i64 } %a, 0
  %bb = extractvalue { ptr, i64 } %b, 0
  %pa = getelementptr i8, ptr %ba, i64 16
  %pb = getelementptr i8, ptr %bb, i64 16
  %less = icmp ult i64 %la, %lb
  %least = select i1 %less, i64 %la, i64 %lb
  %order = call i32 @memcmp(ptr %pa, ptr %pb, i64 %least)
  %same = icmp eq i32 %order, 0
  %inside = sext i32 %order to i64
  %long = sub i64 %la, %lb
  %answer = select i1 %same, i64 %long, i64 %inside
  ret i64 %answer
}
declare i32 @bcmp(ptr, ptr, i64)
declare i32 @memcmp(ptr, ptr, i64)
define internal ptr @take(i64 %size) inlinehint {
  %up = add i64 %size, 15
  %steps = lshr i64 %up, 4
  %kind = sub i64 %steps, 1
  %small = icmp ult i64 %kind, 64
  br i1 %small, label %look, label %call, !prof !1
look:
  %slot = getelementptr ptr, ptr getelementptr (i8, ptr @tt_state, i64 64), i64 %kind
  %first = load ptr, ptr %slot
  %empty = icmp eq ptr %first, null
  br i1 %empty, label %call, label %taken, !prof !0
taken:
  %next = load ptr, ptr %first
  store ptr %next, ptr %slot
  %live = load i64, ptr getelementptr (i8, ptr @tt_state, i64 40)
  %more = add i64 %live, 1
  store i64 %more, ptr getelementptr (i8, ptr @tt_state, i64 40)
  ret ptr %first
call:
  %made = call ptr @tt_alloc(ptr @tt_state, i64 %size)
  ret ptr %made
}
define internal void @give(ptr %place) inlinehint {
  %at = ptrtoint ptr %place to i64
  %region = load i64, ptr getelementptr (i8, ptr @tt_state, i64 48)
  %limit = load i64, ptr getelementptr (i8, ptr @tt_state, i64 56)
  %inside = sub i64 %at, %region
  %held = icmp ult i64 %inside, %limit
  br i1 %held, label %keep, label %call, !prof !1
keep:
  %page = call ptr @llvm.ptrmask.p0.i64(ptr %place, i64 -65536)
  %kind = load i64, ptr %page
  %slot = getelementptr ptr, ptr getelementptr (i8, ptr @tt_state, i64 64), i64 %kind
  %first = load ptr, ptr %slot
  store ptr %first, ptr %place
  store ptr %place, ptr %slot
  %live = load i64, ptr getelementptr (i8, ptr @tt_state, i64 40)
  %less = sub i64 %live, 1
  store i64 %less, ptr getelementptr (i8, ptr @tt_state, i64 40)
  ret void
call:
  call void @tt_free(ptr @tt_state, ptr %place)
  ret void
}
declare ptr @llvm.ptrmask.p0.i64(ptr, i64)
define internal void @copy_text(ptr %to, ptr %from, i64 %n) inlinehint {
  %long = icmp ugt i64 %n, 16
  br i1 %long, label %more, label %short
more:
  %longer = icmp ugt i64 %n, 32
  br i1 %longer, label %call, label %sixteen
sixteen:
  %at16 = sub i64 %n, 16
  %from16 = getelementptr i8, ptr %from, i64 %at16
  %to16 = getelementptr i8, ptr %to, i64 %at16
  %head16 = load <2 x i64>, ptr %from, align 1
  %tail16 = load <2 x i64>, ptr %from16, align 1
  store <2 x i64> %head16, ptr %to, align 1
  store <2 x i64> %tail16, ptr %to16, align 1
  ret void
call:
  call void @llvm.memcpy.p0.p0.i64(ptr %to, ptr %from, i64 %n, i1 false)
  ret void
short:
  %eight = icmp uge i64 %n, 8
  br i1 %eight, label %two, label %less
two:
  %at2 = sub i64 %n, 8
  %from2 = getelementptr i8, ptr %from, i64 %at2
  %to2 = getelementptr i8, ptr %to, i64 %at2
  %head2 = load i64, ptr %from, align 1
  %tail2 = load i64, ptr %from2, align 1
  store i64 %head2, ptr %to, align 1
  store i64 %tail2, ptr %to2, align 1
  ret void
less:
  %four = icmp uge i64 %n, 4
  br i1 %four, label %half, label %few
half:
  %at4 = sub i64 %n, 4
  %from4 = getelementptr i8, ptr %from, i64 %at4
  %to4 = getelementptr i8, ptr %to, i64 %at4
  %head4 = load i32, ptr %from, align 1
  %tail4 = load i32, ptr %from4, align 1
  store i32 %head4, ptr %to, align 1
  store i32 %tail4, ptr %to4, align 1
  ret void
few:
  %none = icmp eq i64 %n, 0
  br i1 %none, label %done, label %three
three:
  %mid = lshr i64 %n, 1
  %last = sub i64 %n, 1
  %from_mid = getelementptr i8, ptr %from, i64 %mid
  %from_last = getelementptr i8, ptr %from, i64 %last
  %to_mid = getelementptr i8, ptr %to, i64 %mid
  %to_last = getelementptr i8, ptr %to, i64 %last
  %one = load i8, ptr %from
  %middle = load i8, ptr %from_mid
  %end = load i8, ptr %from_last
  store i8 %one, ptr %to
  store i8 %middle, ptr %to_mid
  store i8 %end, ptr %to_last
  br label %done
done:
  ret void
}
define internal void @keep_text(ptr %b) alwaysinline {
  %n = load i64, ptr %b
  %fixed = icmp slt i64 %n, 0
  br i1 %fixed, label %done, label %counted
counted:
  %more = add i64 %n, 1
  store i64 %more, ptr %b
  br label %done
done:
  ret void
}
define internal void @drop_text(ptr %b) alwaysinline {
  %n = load i64, ptr %b
  %fixed = icmp slt i64 %n, 0
  br i1 %fixed, label %done, label %counted
counted:
  %last = icmp eq i64 %n, 1
  br i1 %last, label %ends, label %fewer
ends:
  call void @give(ptr %b)
  br label %done
fewer:
  %less = sub i64 %n, 1
  store i64 %less, ptr %b
  br label %done
done:
  ret void
}
define internal i1 @is_class(ptr %from, ptr %wanted) {
  br label %look
look:
  %at = phi ptr [ %from, %0 ], [ %base, %up ]
  %same = icmp eq ptr %at, %wanted
  br i1 %same, label %yes, label %more
more:
  %none = icmp eq ptr %at, null
  br i1 %none, label %no, label %up
up:
  %base = load ptr, ptr %at
  br label %look
yes:
  ret i1 true
no:
  ret i1 false
}
declare ptr @tt_alloc(ptr, i64) allocsize(1)
declare ptr @tt_alloc_many(ptr, i64, i64) allocsize(1, 2)
declare ptr @tt_grown(ptr, ptr, i64, i64) allocsize(2, 3)
declare void @tt_free(ptr, ptr)
declare void @tt_drop(ptr, ptr, ptr, i64)
declare void @tt_drop_kept(ptr)
declare void @llvm.memcpy.p0.p0.i64(ptr, ptr, i64, i1)
declare void @llvm.memmove.p0.p0.i64(ptr, ptr, i64, i1)
declare void @llvm.trap()
";
