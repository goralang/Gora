# LLVM 生成与运行时

[生成器](../../examples/compiler/llvm.gr) 将 Gora IR 转为 LLVM 文本。函数名用模块编号区分，语句块转换为基本块和跳转。命令行、HTTP 服务与开发服务有不同入口。普通应用的 IR 已包含运行时。

## 平台边界

`internal/llvm/runtime.ll`、`values.ll` 和当前平台的 `posix.ll`、`darwin.ll` 或 `windows.ll` 构成前缀。平台接口处理参数、标准流、文件、线程及网络。运行时用统一值表示标量、文本、容器、结果和通道，跨 ABI 通过指针和固定宽度整数传递数据。

服务使用[请求解析](../../internal/llvm/runtime/input.c)、[任务与通道](../../internal/llvm/runtime/tasks.c)、[模板转义](../../internal/llvm/runtime/html.c)和[静态资源](../../internal/llvm/runtime/assets.c)。请求内任务与通道在请求结束时回收。开发模式仅在成功监听后发出就绪信号。

[宿主接口](../../toolchain/host.c) 提供进程创建、参数引用、文件身份检查、临时目录与子进程回收。编译器通过内部 `std/driver` 调用这些接口，链接时加入 `host.o`。用户应用无需携带编译器。

## 运行时位置

生成器按模块把 IR 的字节偏移关联到词法单元的行列。模块路径作为常量写入程序。操作数求值后、执行可能失败的操作前，生成器调用 `locate` 更新当前线程的位置。循环回到条件判断时重新设置循环位置，避免沿用循环体或被调用函数的最后一条记录。

[诊断实现](../../internal/llvm/runtime/diagnostics.c)在固定大小的栈缓冲区中组装错误行，不读取源码或打印请求正文。超长路径只保留末尾，控制字符替换为 `?`。请求线程和任务线程独立记录位置，沿用原有的取消和清理流程。用户可见行为见[运行时诊断](../spec/02-compiler.md#运行时诊断)。

## 更新运行时

修改 [C11 源码](../../internal/llvm/runtime) 后，使用 Clang 23 执行 `python3 scripts/generate_llvm.py`，复核各平台 IR 差异。Unicode 17.0.0 简单大小写和类别范围保存在 `ranges.inc`。只有维护运行时才需要刷新已提交的 IR。改动后运行[本地和六平台验收](../TESTING.md)。
