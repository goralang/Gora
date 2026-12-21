; Gora runtime for 64-bit targets. Each value owns its payload.
; Tags: 0 none, 1 signed integer, 2 boolean, 3 string, 4 array, 5 dict,
; 6 record, 7 object, 8 result, 9 request, 10 input, 11 JSON number, 12 channel. Heap operations are in values.ll.
source_filename = "gora.gr"
%V = type { i64, i64 }
@depth = internal thread_local global i32 0
@message = private constant [61 x i8] c"Gora runtime error: invalid value or resource limit exceeded\0A"
declare void @exit(i32) noreturn
declare {i64,i1} @llvm.sadd.with.overflow.i64(i64, i64)
declare {i64,i1} @llvm.ssub.with.overflow.i64(i64, i64)
declare {i64,i1} @llvm.smul.with.overflow.i64(i64, i64)

define internal void @fail() noreturn {
  call void @request_abort()
  call void @output(i32 2, ptr @message, i32 61)
  call void @cleanup()
  call void @exit(i32 1)
  unreachable
}

define internal void @require(i1 %ok) {
  br i1 %ok, label %done, label %bad
bad:
  call void @fail()
  unreachable
done:
  ret void
}

define internal void @enter() {
  call void @request_call()
  %n = load i32, ptr @depth
  %ok = icmp ult i32 %n, 128
  call void @require(i1 %ok)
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

define internal i64 @as(%V %v, i64 %tag) {
  %t = extractvalue %V %v, 0
  %ok = icmp eq i64 %t, %tag
  call void @require(i1 %ok)
  %n = extractvalue %V %v, 1
  ret i64 %n
}

define internal i1 @truth(%V %v) {
  %n = call i64 @as(%V %v, i64 2)
  %b = icmp ne i64 %n, 0
  ret i1 %b
}

define internal void @quit(%V %v) noreturn {
  %n = call i64 @as(%V %v, i64 1)
  %ok = icmp ule i64 %n, 255
  call void @require(i1 %ok)
  call void @request_abort()
  %code = trunc i64 %n to i32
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
  call void @require(i1 %ok)
  %n = extractvalue {i64,i1} %pair, 0
  %v = insertvalue %V { i64 1, i64 0 }, i64 %n, 1
  ret %V %v
}

; Never execute sdiv or srem for INT64_MIN / -1, including at -O0.
define internal %V @divide(i64 %a, i64 %b, i1 %remainder) {
  %nonzero = icmp ne i64 %b, 0
  call void @require(i1 %nonzero)
  %min = icmp eq i64 %a, -9223372036854775808
  %minus = icmp eq i64 %b, -1
  %overflow = and i1 %min, %minus
  br i1 %overflow, label %special, label %normal
special:
  call void @require(i1 %remainder)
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
