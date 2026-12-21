declare i64 @write(i32, ptr, i64)

define internal void @init() {
  ret void
}

define internal void @output(i32 %fd, ptr %bytes, i32 %size) {
  %n = zext i32 %size to i64
  call i64 @write(i32 %fd, ptr %bytes, i64 %n)
  ret void
}
