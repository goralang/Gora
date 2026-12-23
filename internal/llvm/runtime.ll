; Gora runtime for 64-bit targets. Each value owns its payload.
; Tags: 0 none, 1 signed integer, 2 boolean, 3 string, 4 array, 5 dict,
; 6 record, 7 object, 8 result, 9 request, 10 input, 11 JSON number, 12 channel,
; 13 events, 14 bytes, 15 binary64 (immediate). Heap operations are in values.ll.
source_filename = "gora.gr"
%V = type { i64, i64 }
@depth = internal thread_local global i32 0
declare void @exit(i32) noreturn
declare {i64,i1} @llvm.sadd.with.overflow.i64(i64, i64)
declare {i64,i1} @llvm.ssub.with.overflow.i64(i64, i64)
declare {i64,i1} @llvm.smul.with.overflow.i64(i64, i64)

define internal void @fail() noreturn {
  call void @memory_error()
  unreachable
}

define internal void @require(i1 %ok, ptr %on_error) {
  br i1 %ok, label %done, label %bad
bad:
  call void %on_error()
  unreachable
done:
  ret void
}

define internal void @enter() {
  call void @request_call()
  %n = load i32, ptr @depth
  %ok = icmp ult i32 %n, 128
  call void @require(i1 %ok, ptr @depth_error)
  %next = add i32 %n, 1
  store i32 %next, ptr @depth
  ret void
}

define internal void @leave() {
  %n = load i32, ptr @depth
  %next = sub i32 %n, 1
  store i32 %next, ptr @depth
  ret void
}

define internal i1 @truth(%V %v) {
  %n = call i64 @as(%V %v, i64 2)
  %b = icmp ne i64 %n, 0
  ret i1 %b
}

define internal void @quit(%V %v) noreturn {
  %n = call i64 @as(%V %v, i64 1)
  %ok = icmp ule i64 %n, 255
  call void @require(i1 %ok, ptr @exit_error)
  call void @request_abort()
  %code = trunc i64 %n to i32
  call void @driver_escape()
  call void @cleanup()
  call void @exit(i32 %code)
  unreachable
}

define internal %V @boolean(i1 %b) {
  %n = zext i1 %b to i64
  %v = insertvalue %V { i64 2, i64 0 }, i64 %n, 1
  ret %V %v
}

define internal %V @checked({i64,i1} %pair) {
  %overflow = extractvalue {i64,i1} %pair, 1
  %ok = xor i1 %overflow, true
  call void @require(i1 %ok, ptr @overflow_error)
  %n = extractvalue {i64,i1} %pair, 0
  %v = insertvalue %V { i64 1, i64 0 }, i64 %n, 1
  ret %V %v
}

; Never execute sdiv or srem for INT64_MIN / -1, including at -O0.
define internal %V @divide(i64 %a, i64 %b, i1 %remainder) {
  %nonzero = icmp ne i64 %b, 0
  call void @require(i1 %nonzero, ptr @zero_error)
  %min = icmp eq i64 %a, -9223372036854775808
  %minus = icmp eq i64 %b, -1
  %overflow = and i1 %min, %minus
  br i1 %overflow, label %special, label %normal
special:
  call void @require(i1 %remainder, ptr @overflow_error)
  ret %V { i64 1, i64 0 }
normal:
  %q = sdiv i64 %a, %b
  %r = srem i64 %a, %b
  %n = select i1 %remainder, i64 %r, i64 %q
  %v = insertvalue %V { i64 1, i64 0 }, i64 %n, 1
  ret %V %v
}

; Dynamic operands can select either concatenation or checked integer addition.
define internal %V @plus(%V %x, %V %y) {
  %tag = extractvalue %V %x, 0
  %str = icmp eq i64 %tag, 3
  br i1 %str, label %strings, label %integers
strings:
  %s = call %V @concat(%V %x, %V %y)
  ret %V %s
integers:
  %a = call i64 @as(%V %x, i64 1)
  %b = call i64 @as(%V %y, i64 1)
  %pair = call {i64,i1} @llvm.sadd.with.overflow.i64(i64 %a, i64 %b)
  %v = call %V @checked({i64,i1} %pair)
  ret %V %v
}

; Keep the integer instructions and overflow checks. Only the matching
; binary64 pair may enter float_op. Operation indices match float.c.
define internal %V @numeric(%V %x, %V %y, i64 %op) {
  %tag = extractvalue %V %x, 0
  %fp = icmp eq i64 %tag, 15
  br i1 %fp, label %real, label %other
real:
  %result = call %V @float_op(%V %x, %V %y, i64 %op)
  ret %V %result
other:
  %add = icmp eq i64 %op, 0
  br i1 %add, label %plus, label %integers
plus:
  %sum = call %V @plus(%V %x, %V %y)
  ret %V %sum
integers:
  %a = call i64 @as(%V %x, i64 1)
  %b = call i64 @as(%V %y, i64 1)
  switch i64 %op, label %bad [
    i64 1, label %sub
    i64 2, label %mul
    i64 3, label %div
    i64 4, label %lt
    i64 5, label %le
    i64 6, label %gt
    i64 7, label %ge
  ]
sub:
  %sp = call {i64,i1} @llvm.ssub.with.overflow.i64(i64 %a, i64 %b)
  %sv = call %V @checked({i64,i1} %sp)
  ret %V %sv
mul:
  %mp = call {i64,i1} @llvm.smul.with.overflow.i64(i64 %a, i64 %b)
  %mv = call %V @checked({i64,i1} %mp)
  ret %V %mv
div:
  %q = call %V @divide(i64 %a, i64 %b, i1 false)
  ret %V %q
lt:
  %less = icmp slt i64 %a, %b
  br label %comparison
le:
  %less_eq = icmp sle i64 %a, %b
  br label %comparison
gt:
  %greater = icmp sgt i64 %a, %b
  br label %comparison
ge:
  %greater_eq = icmp sge i64 %a, %b
  br label %comparison
comparison:
  %test = phi i1 [%less, %lt], [%less_eq, %le], [%greater, %gt], [%greater_eq, %ge]
  %answer = call %V @boolean(i1 %test)
  ret %V %answer
bad:
  unreachable
}
