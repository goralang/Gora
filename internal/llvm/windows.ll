declare i32 @_write(i32, ptr, i32)
declare i32 @_setmode(i32, i32)

define internal void @init() {
  ; Keep stdout and stderr byte-for-byte identical to the other targets.
  call i32 @_setmode(i32 1, i32 32768)
  call i32 @_setmode(i32 2, i32 32768)
  ret void
}

define internal void @output(i32 %fd, ptr %bytes, i32 %size) {
  call i32 @_write(i32 %fd, ptr %bytes, i32 %size)
  ret void
}
