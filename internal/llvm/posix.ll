declare i64 @write(i32, ptr, i64)

define internal void @init() {
  ret void
}

define internal void @output(i32 %fd, ptr %bytes, i32 %size) {
entry:
  br label %write
write:
  %p = phi ptr [ %bytes, %entry ], [ %next, %more ]
  %left = phi i32 [ %size, %entry ], [ %rest, %more ]
  %n = zext i32 %left to i64
  %written = call i64 @write(i32 %fd, ptr %p, i64 %n)
  %count = trunc i64 %written to i32
  %ok = icmp sgt i32 %count, 0
  br i1 %ok, label %more, label %error
more:
  %rest = sub i32 %left, %count
  %next = getelementptr i8, ptr %p, i32 %count
  %done = icmp eq i32 %rest, 0
  br i1 %done, label %end, label %write
error:
  ; A failed stderr write must not recursively enter the error reporter.
  call void @cleanup()
  call void @exit(i32 1)
  unreachable
end:
  ret void
}
