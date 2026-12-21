declare i32 @_write(i32, ptr, i32)
declare i32 @_setmode(i32, i32)

define internal void @init() {
  ; Keep stdout and stderr byte-for-byte identical to the other targets.
  call i32 @_setmode(i32 1, i32 32768)
  call i32 @_setmode(i32 2, i32 32768)
  ret void
}

define internal void @output(i32 %fd, ptr %bytes, i32 %size) {
entry:
  br label %write
write:
  %p = phi ptr [ %bytes, %entry ], [ %next, %more ]
  %left = phi i32 [ %size, %entry ], [ %rest, %more ]
  %count = call i32 @_write(i32 %fd, ptr %p, i32 %left)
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
