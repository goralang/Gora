# Gora IR

Gora IR 位于语义检查、静态求值和 LLVM 生成之间。它描述语言操作，保留词法作用域与源码位置，平台 ABI 在 LLVM 层处理。

- [Step](../../examples/compiler/ir.gr) 描述一个表达式操作。操作按后缀顺序排列，`n` 指示消耗的操作数个数，结果压回栈。`kind` 为空代表动态值。
- `guard` 在左操作数求值后检查布尔类型，按需跳过右侧直到配对的 `logic`。两步共用运算符位置，校验器核对嵌套与栈高度。LLVM 用条件跳转和 `phi` 合并结果。`not` 单独取反。
- `try` 消耗一个结果。成功路径只提取一次载荷，错误路径核对结果标注，将原值交给函数的统一清理出口。静态求值器也通过原有返回帧退出，丢弃当前函数剩余任务。
- `Action` 与表达式列表组成语句。进入与离开块使用显式标记，局部绑定由名称和词法深度确定。
- `Route` 保存路径、请求名和并发标志。`Mount` 保存 URL 前缀、资源目录及声明位置。模块按依赖优先的顺序生成。
- 校验器检查栈与块结构。生成器拒绝未支持的操作，报告 E089。

## 查看结果

```sh
./dist/sdk/gorac ir examples/modules.gr
./dist/sdk/gorac emit examples/modules.gr > modules.ll
```

第一条命令由[调试输出模块](../../examples/compiler/emit.gr)写出 JSON，`version` 为 1，`modules` 的最后一项为入口。第二条输出 LLVM 文本。两种输出都可能包含应用源码常量与资源，分享前应检查内容。
