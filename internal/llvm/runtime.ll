; Gora CLI runtime for 64-bit targets. Each value owns its payload.
; Tags: 0 none, 1 signed integer, 2 boolean, 3 immutable scalar array.
%V = type { i64, i64 }
%Vec = type { i64, i64, [0 x %V] }
@depth = internal global i32 0
@message = private constant [61 x i8] c"Gora runtime error: invalid value or resource limit exceeded\0A"
declare void @exit(i32) noreturn
declare ptr @malloc(i64)
declare void @free(ptr)
declare {i64,i1} @llvm.sadd.with.overflow.i64(i64, i64)
declare {i64,i1} @llvm.ssub.with.overflow.i64(i64, i64)
declare {i64,i1} @llvm.smul.with.overflow.i64(i64, i64)

define internal void @fail() noreturn {
  call void @output(i32 2, ptr @message, i32 61)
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
  %code = trunc i64 %n to i32
  call void @exit(i32 %code)
  unreachable
}

; Slots and function parameters own their values. Reading a slot retains
; the array. Replacing the slot moves the new value and drops the old one.
define internal %V @read_slot(ptr %slot) {
  %v = load %V, ptr %slot
  %t = extractvalue %V %v, 0
  %array = icmp eq i64 %t, 3
  br i1 %array, label %retain, label %done
retain:
  %addr = extractvalue %V %v, 1
  %p = inttoptr i64 %addr to ptr
  %rc = load i64, ptr %p
  %next = add i64 %rc, 1
  store i64 %next, ptr %p
  br label %done
done:
  ret %V %v
}

define internal void @drop(%V %v) {
  %t = extractvalue %V %v, 0
  %array = icmp eq i64 %t, 3
  br i1 %array, label %release, label %done
release:
  %addr = extractvalue %V %v, 1
  %p = inttoptr i64 %addr to ptr
  %rc = load i64, ptr %p
  %next = sub i64 %rc, 1
  store i64 %next, ptr %p
  %last = icmp eq i64 %next, 0
  br i1 %last, label %destroy, label %done
destroy:
  call void @free(ptr %p)
  br label %done
done:
  ret void
}

define internal void @put(ptr %slot, %V %v, i1 %assign) {
  %old = load %V, ptr %slot
  %a = extractvalue %V %old, 0
  %b = extractvalue %V %v, 0
  %same = icmp eq i64 %a, %b
  %ok = select i1 %assign, i1 %same, i1 true
  call void @require(i1 %ok)
  call void @drop(%V %old)
  store %V %v, ptr %slot
  ret void
}

define internal %V @array(i64 %count) {
  %ok = icmp ule i64 %count, 1048576
  call void @require(i1 %ok)
  %end = getelementptr %Vec, ptr null, i32 0, i32 2, i64 %count
  %size = ptrtoint ptr %end to i64
  %p = call ptr @malloc(i64 %size)
  %allocated = icmp ne ptr %p, null
  call void @require(i1 %allocated)
  store i64 1, ptr %p
  %len = getelementptr %Vec, ptr %p, i32 0, i32 1
  store i64 %count, ptr %len
  %addr = ptrtoint ptr %p to i64
  %v = insertvalue %V { i64 3, i64 0 }, i64 %addr, 1
  ret %V %v
}

define internal void @fill(%V %a, i64 %i, %V %v) {
  %t = extractvalue %V %v, 0
  %scalar = icmp ult i64 %t, 3
  call void @require(i1 %scalar)
  %addr = extractvalue %V %a, 1
  %p = inttoptr i64 %addr to ptr
  %slot = getelementptr %Vec, ptr %p, i32 0, i32 2, i64 %i
  store %V %v, ptr %slot
  ret void
}

; size and item borrow the array for iteration. len and index consume it.
define internal i64 @size(%V %a) {
  %addr = call i64 @as(%V %a, i64 3)
  %p = inttoptr i64 %addr to ptr
  %slot = getelementptr %Vec, ptr %p, i32 0, i32 1
  %n = load i64, ptr %slot
  ret i64 %n
}

define internal %V @item(%V %a, i64 %i) {
  %n = call i64 @size(%V %a)
  %ok = icmp ult i64 %i, %n
  call void @require(i1 %ok)
  %addr = extractvalue %V %a, 1
  %p = inttoptr i64 %addr to ptr
  %slot = getelementptr %Vec, ptr %p, i32 0, i32 2, i64 %i
  %v = load %V, ptr %slot
  ret %V %v
}

define internal %V @len(%V %a) {
  %n = call i64 @size(%V %a)
  call void @drop(%V %a)
  %v = insertvalue %V { i64 1, i64 0 }, i64 %n, 1
  ret %V %v
}

define internal %V @index(%V %a, %V %key) {
  %i = call i64 @as(%V %key, i64 1)
  %v = call %V @item(%V %a, i64 %i)
  call void @drop(%V %a)
  ret %V %v
}

define internal %V @boolean(i1 %b) {
  %n = zext i1 %b to i64
  %v = insertvalue %V { i64 2, i64 0 }, i64 %n, 1
  ret %V %v
}

define internal %V @equal(%V %x, %V %y, i1 %invert) {
  %a = extractvalue %V %x, 0
  %b = extractvalue %V %y, 0
  %same = icmp eq i64 %a, %b
  %xn = icmp eq i64 %a, 0
  %yn = icmp eq i64 %b, 0
  %none = or i1 %xn, %yn
  %scalar = icmp ult i64 %a, 3
  %valid = and i1 %same, %scalar
  %ok = or i1 %none, %valid
  call void @require(i1 %ok)
  %i = extractvalue %V %x, 1
  %j = extractvalue %V %y, 1
  %eq = icmp eq i64 %i, %j
  %match = and i1 %same, %eq
  %out = xor i1 %match, %invert
  call void @drop(%V %x)
  call void @drop(%V %y)
  %v = call %V @boolean(i1 %out)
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

@yes = private constant [4 x i8] c"true"
@no = private constant [5 x i8] c"false"
@none = private constant [4 x i8] c"none"

define internal void @char(i8 %ch) {
  %buf = alloca i8
  store i8 %ch, ptr %buf
  call void @output(i32 1, ptr %buf, i32 1)
  ret void
}

define internal void @decimal(i64 %value) {
entry:
  %buf = alloca [21 x i8]
  %negative = icmp slt i64 %value, 0
  %abs = sub i64 0, %value
  %mag = select i1 %negative, i64 %abs, i64 %value
  br label %digits
digits:
  %n = phi i64 [ %mag, %entry ], [ %next, %digits ]
  %i = phi i32 [ 20, %entry ], [ %pos, %digits ]
  %rem = urem i64 %n, 10
  %small = trunc i64 %rem to i8
  %digit = add i8 %small, 48
  %pos = sub i32 %i, 1
  %slot = getelementptr i8, ptr %buf, i32 %pos
  store i8 %digit, ptr %slot
  %next = udiv i64 %n, 10
  %more = icmp ne i64 %next, 0
  br i1 %more, label %digits, label %done
done:
  %start = sub i32 %pos, 1
  %sign = getelementptr i8, ptr %buf, i32 %start
  store i8 45, ptr %sign
  %offset = select i1 %negative, i32 %start, i32 %pos
  %s = getelementptr i8, ptr %buf, i32 %offset
  %len = sub i32 20, %offset
  call void @output(i32 1, ptr %s, i32 %len)
  ret void
}

define internal void @print(%V %v) {
  %tag = extractvalue %V %v, 0
  %n = extractvalue %V %v, 1
  switch i64 %tag, label %array [i64 0, label %nil i64 1, label %int i64 2, label %bool]
nil:
  call void @output(i32 1, ptr @none, i32 4)
  ret void
int:
  call void @decimal(i64 %n)
  ret void
bool:
  %b = icmp ne i64 %n, 0
  %s = select i1 %b, ptr @yes, ptr @no
  %size = select i1 %b, i32 4, i32 5
  call void @output(i32 1, ptr %s, i32 %size)
  ret void
array:
  call void @char(i8 91)
  %len = call i64 @size(%V %v)
  br label %test
test:
  %i = phi i64 [0, %array], [%next, %body]
  %more = icmp ult i64 %i, %len
  br i1 %more, label %sep, label %end
sep:
  %first = icmp eq i64 %i, 0
  br i1 %first, label %body, label %space
space:
  call void @char(i8 32)
  br label %body
body:
  %item = call %V @item(%V %v, i64 %i)
  call void @print(%V %item)
  %next = add i64 %i, 1
  br label %test
end:
  call void @char(i8 93)
  call void @drop(%V %v)
  ret void
}
