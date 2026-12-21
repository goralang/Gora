# v0.5.0 · 类型约束与结构化错误

> 这是 v0.5.0 的设计记录。现行示例见[记录与错误分支](../guides/cli.md)，LLVM 迁移进度见[开发计划](../../ROADMAP.md)。

**v0.5.0 已实现 P0、两项 P1 和 P2。** 第一节的对照程序也可以在 [v0.4.0](https://github.com/goralang/Gora/tree/v0.4.0) 运行。[字段标注](../../examples/fields.gr)、[诊断](../../examples/diagnostics.gr)和[自动定位](../../examples/positions.gr)三个示例需要 v0.5.0。当前行为以[语言规范](../spec/01-language.md)为准。

本版用读取单词的例子检验类型系统。成功时返回带源码范围的 `Token`，失败时返回同样带范围的 `Diagnostic`。另一个函数转发结果后，调用者仍能读取起止位置。若把诊断字段写到成功分支，`gorac check` 应在运行前指出错误。

## 对照程序 · v0.4.0 可运行

将以下代码保存为 `probe.gr`。它只区分空串和非空串，输入从字节 0 开始，示例只传 ASCII。现有命名类型可以保存扁平字段。失败分支只能收到文本，需要另行约定位置的传递方式。

```gora
type Token { text, start, end }

word(text) => {
    if len(text) == 0 {
        ret err("empty")
    }
    ret ok(Token(text, 0, len(text)))
}

main() => {
    loop text in ["abc", ""] {
        word(text) ? {
            ok(t) => {
                print(t.text, t.start, t.end)
            }
            err(e) => {
                print(e)
            }
        }
    }
}
```

在发布包解压目录执行 `./gorac check probe.gr` 和 `./gorac run probe.gr`。第二条命令需要 Go 1.22 或更高版本，预期退出码为 0，输出如下。

```text
abc 0 3
empty
```

另外保留[文本与命名类型](../../examples/text.gr)、[结果匹配](../../examples/results.gr)和[文件复制](../../examples/copy.gr)作为回归样例。当前 `len` 计算码点数，`len("中😀")` 为 2，不能用它代替 UTF-8 的 7 个字节。

## P0 · 可选字段标注（已实现）

`type Span { start: int, end: int }` 同时支持 `Span(0, 3)` 和 `Span { end: 3, start: 0 }`。两种构造按源码顺序各求值一次，约束按声明位置或字段名匹配。

- 字段可单独标注 `int`、`string` 或 `bool`。`int` 沿用有符号 64 位整数。禁止隐式转换，标注字段不接受 `none`。标注只约束类型，`start <= end` 由应用判断。
- `type Item { valid: bool, value }` 中的 `value` 沿用无标注字段规则。现有 `type Token { kind, val }`、`none`、一维标量数组、按键读取与 `let~` 的赋值规则保持不变。
- 类型词只在标注位置解释，不增加全局保留字。原有同名变量、函数和类型仍可声明。标注中的三个基础类型名优先表示标量。
- `Span("0", 3)` 和 `Span { start: 0, end: false }` 在检查阶段定位到不匹配的表达式，给出字段、期望类型与实际类型。未调用函数和未选分支中也检查已知类型，不执行副作用。
- 无法静态判定的值在构造时校验。动态路由先沿用请求体读取规则，缺失的点号字段返回 400，超限返回 413。成功读出字符串却传给 `int` 属于程序类型错误，返回 500。命令行程序报告运行时错误并非零退出。

## P1 · 共享源码范围（已实现）

引入命名类型作为显式字段类型，让两个记录共用一份 `Span` 定义。把下面的声明和下一节的函数片段保存在同一个 `.gr` 文件中即可运行。

```gora
type Span { start: int, end: int }
type Token { text: string, span: Span }
type Diagnostic { code: string, message: string, span: Span }
```

先收集声明，再解析引用，允许前向引用。字段按类型名匹配。即使 `Range` 的字段完全相同，也不能用 `Range(0, 3)` 或匿名对象代替 `Span(0, 3)`。拒绝未定义的类型、自引用和间接循环，错误指向引用处，并显示循环路径。

`Token("abc", Span(0, 3)).span.end` 应为 3。路由直接返回该记录时，静态预计算与动态执行均应得到 `{"text":"abc","span":{"start":0,"end":3}}`，按 JSON 结构比较。嵌套记录沿用原字段名，不能泄露内部类型名。按实际展开次数累计嵌套输出开销，重复引用也计入 16 MiB 预算，超限时不发送部分响应。

普通对象、未标注字段、模板占位符和数组不因此接受任意嵌套记录。请求 JSON 的原样转发规则保持不变。

## P1 · 跨函数结果检查（已实现）

可在参数列表后标注 `: result[成功类型, 错误类型]`。先支持成功类型为标量或命名类型，错误类型为 `string` 或命名类型。`result` 只在此处有特殊含义。复用 `ok`、`err` 和 `?`，不引入通用泛型语法。

```gora
word(text, start, end): result[Token, Diagnostic] => {
    let span = Span(start, end)
    if len(text) == 0 {
        ret err(Diagnostic("empty", "缺少单词", span))
    }
    ret ok(Token(text, span))
}

read_word(text, start, end): result[Token, Diagnostic] => word(text, start, end)

main() => {
    read_word("", 11, 11) ? {
        ok(t) => {
            print(t.text, t.span.start)
        }
        err(d) => {
            print(d.code, d.span.start, d.span.end)
        }
    }
}
```

预期输出 `empty 11 11`。改为 `read_word("abc", 11, 14)` 时输出 `abc 11`。这一步由调用者传入已核对的位置，便于单独验证类型传递。

- 收集签名后检查表达式函数及块函数的全部返回路径。声明了结果类型的函数必须返回相符的结果。对上例的 `result[Token, Diagnostic]` 而言，直接返回 `Token`、把 `Diagnostic` 放进 `ok`、返回 `err("empty")` 或转发错误类型不一致的结果都应失败。类型暂未知的值在函数返回时检查。
- 匹配时只执行一次调用。直接匹配或先用 `let` 绑定结果，编译器分别检查 `t` 和 `d` 的类型。即使样例只走失败分支，`t.code` 和 `d.text` 也都应在检查阶段报错。若经过未标注的函数转发或可能被重新赋值的 `let~` 绑定，无法证明类型时推迟到运行时检查，不能假定所有错误值都是字符串。
- 新增的命名错误值先限于有相应结果标注的返回位置。无标注代码的 `err(message)`、文件操作的字符串错误、空字符串失败和 `ok(false)` 继续可用。`?` 仍需两个分支，结果值不能直接写进 JSON。

## P2 · 核对 UTF-8 源码位置（已实现）

[positions.gr](../../examples/positions.gr) 读取不超过 64 KiB 的 UTF-8 文件，跳过空白和行注释，识别首个 ASCII 标识符或报告意外字符。运行步骤见[示例指南](../EXAMPLES.md)。记录从 0 开始的 UTF-8 字节半开区间 `[start, end)`。行列从 1 开始，以换行符分行，列按 Unicode 码点计算。下表的 `\n` 表示实际换行。

| 输入 | 预期结果 | 字节范围 | 起始行、列 |
| --- | --- | --- | --- |
| `abc` | 单词 `abc` | `[0, 3)` | 1 行 1 列 |
| `// 中😀\nabc` | 单词 `abc` | `[11, 14)` | 2 行 1 列 |
| `// 中😀\n  @` | 非法字符 `@` | `[13, 14)` | 2 行 3 列 |
| `😀` | 非法字符 `😀` | `[0, 4)` | 1 行 1 列 |
| `// 中😀\n` | 文件结尾 | `[11, 11)` | 2 行 1 列 |

[对照测试](https://github.com/goralang/Gora/blob/v0.5.0/cmd/gorac/positions_test.go)调用 [Go 版词法器](https://github.com/goralang/Gora/blob/v0.5.0/internal/lexer/lexer.go)核对起点和原文，按原文的 UTF-8 长度计算终点，再用[诊断输出](https://github.com/goralang/Gora/blob/v0.5.0/internal/diag/diag.go)核对行列。文件结尾的起点和终点均为输入字节数。测试还覆盖空文件、CRLF、制表符、组合字符和文件大小边界。

另用 Go 版诊断单独验证同一行的多字节字符。对于 `"中😀"@`，`@` 的字节偏移是 9，显示位置是第 1 行第 5 列。这个用例无需示例程序解析字符串字面量。

`byte_len(text)` 获取 UTF-8 字节数，`len`、索引和切片保留码点语义。静态与动态求值共用实现，同名函数或构造器优先。示例按 LF 分行，每跳过一行就累计该行的字节数和 LF 的一个字节。当前行的缩进按码点数计算列号，再用 `byte_len` 计算前缀占用的字节数。

## 实现顺序与验收

| 步骤 | 需要验证的行为 |
| --- | --- |
| 1. 固定兼容行为 | 给上述对照程序、无标注字段、同名标识符、两种构造及字符串错误补测试。保留重复字段、缺失字段、未知字段和参数数量诊断 |
| 2. 解析与格式化 | 在语法树保留字段名、类型引用和返回标注的位置。验证中英文诊断指向错误标记，`fmt` 连续运行两次输出相同 |
| 3. 检查与执行 | 将静态类型信息与求值结果分开，区分未知类型和 `none`。逐项验证 `check`、静态路由、动态路由和命令行程序。检查时不能读写文件 |
| 4. 生成 Go 并回归 | 先沿用 `Record` 与现有结果表示。对照 `emit` 生成程序和 `build` 产物的输出、状态码及退出码。检查嵌套开销、错误分支和请求隔离 |

每个优先级完成后运行 `python3 scripts/check.py`，同步更新[规范](../spec/01-language.md)、[诊断说明](../spec/02-compiler.md)和[Go 映射](../spec/03-go.md)。发布前按[发布手册](../RELEASING.md)验收。完整词法器迁移、模块系统、通用容器以及 Go 后端的泛型改写均不在本版范围内，阶段安排见[路线图](../../ROADMAP.md)和[自举方案](bootstrap.md)。
