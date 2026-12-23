# 编译器结构

| 阶段 | 代码与职责 |
| --- | --- |
| 驱动 | [gorac.gr](../../examples/gorac.gr) 解析参数，协调格式化、检查、链接和重载 |
| 前端 | [扫描与解析](../../examples/frontend)共享[格式化词法器](../../examples/gorafmt/lexer.gr)。[模块加载](../../examples/compiler/modules.gr)按依赖顺序组织编译 |
| 分析 | [符号](../../examples/compiler/symbols.gr)、[表达式](../../examples/compiler/expr.gr)、[语句](../../examples/compiler/body.gr)检查作用域、类型与控制流 |
| 静态求值 | [fold.gr](../../examples/compiler/fold.gr) 处理可静态求值的路由。[视图](../../examples/compiler/views.gr)与[资源](../../examples/compiler/resources.gr)检查模板、路径和预算 |
| 中间表示 | [Gora IR](ir.md) 保留语言操作、源码偏移和绑定深度，校验后交给生成器 |
| 代码生成 | [LLVM 后端](llvm.md)写出宿主 IR。Clang 生成机器码并驱动系统链接器 |
| 自举 | [引导与恢复](bootstrap.md)解释固定材料、更新方法和重建证据 |

[数值兼容性与浮点设计](numbers.md)区分当前回归要求与尚待实现的数值规则。

面向用户的行为以[语言规范](../spec/01-language.md)和[命令行手册](../spec/02-compiler.md)为准。
