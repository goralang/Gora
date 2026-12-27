# 认识 Gora

Gora 是一门用于编写命令行工具和 HTTP 服务的编译型语言。一个 `.gr` 文件就能运行。程序长大后，可以把规则提取到本地模块，让命令行和服务共用同一段代码。

## 这门语言怎样组织程序

| 设计选择 | 写程序时意味着什么 |
| --- | --- |
| 由入口决定程序形态 | 命令行工具从 `main()` 开始，HTTP 服务用 `app` 声明端口和路由。两种入口可以导入同一份库 |
| 默认不可重新赋值 | 用 `let` 保存计算结果，只在需要更新的局部变量旁写 `let~`。读代码时可以直接看出哪些状态会变化 |
| 成功和失败都是值 | 函数用 `ok` 或 `err` 返回结果，调用者用 `?` 分支处理。不同入口可为同一个错误选择退出码或 HTTP 状态码 |
| 约束可以逐步加入 | 记录字段和函数的结果值可带类型标注。检查器验证已知约束，动态输入仍需运行时检查 |
| 编译到本机 | 构建时通过 LLVM 生成目标代码。普通程序运行时无需安装 Gora 编译器或 Go 工具链 |

下面用一份活动报名名单串起三个问题。怎样处理文本？遇到无效输入时由谁决定怎么办？把工具改成服务，要重写多少代码？

[第一个程序](#第一个程序) · [提取名单规则](#提取名单规则) · [命令行入口](#命令行入口) · [HTTP 入口](#http-入口) · [编译与运行](#编译与运行) · [适用范围](#适用范围)

## 第一个程序

准备好[本机工具链](guides/llvm.md)，在解压目录里新建 `names.gr`，用 UTF-8 保存。下文使用 `./gorac`，Windows 在 Developer PowerShell 中换成 `.\gorac.exe`。从仓库构建时，在仓库根目录用 `./dist/sdk/gorac`。

```gora
main() => {
    let names = split("Ada,Lin,梅", ",")
    print(len(names), names[2])
}
```

```sh
./gorac check names.gr
./gorac run names.gr
```

检查成功时没有输出。运行后打印 `3 梅`。试着在字符串末尾加上 `,Sam`，输出会变成 `4 梅`。长度变了，下标 2 仍指向第三项。

从这几行可以读出 Gora 的基本写法。

- `main()` 是命令行入口。`=>` 引出函数体，大括号把语句放在一起。行尾不用分号，`//` 后面是注释。
- `let` 把一个值绑定到名字。`split` 返回数组，`len` 在这里计算元素个数。`print` 用一个空格分开多个值，最后换行。
- 表达式函数可以省略大括号和 `ret`，例如 `twice(n) => n + n`。块函数用 `ret` 返回值。
- 源码区分大小写。标识符使用英文字母、数字和下划线，首字符不能是数字。字符串支持中文和表情。`len("中😀")` 得到 2 个 Unicode 码点，`byte_len("中😀")` 得到 7 个 UTF-8 字节。

## 提取名单规则

真实名单可能是 `" Ada, 梅, Ada, ,Lin "`。直接拆开有五项，但只有三位不同的报名者。我们约定去掉名字两端的空白、略过空项、按首次出现顺序去重。大小写不同视为不同名字。这里的逗号只做分隔符，名字本身不能包含逗号。

在同一目录再建三个文件。`roster.gr` 保存规则，`report.gr` 和 `server.gr` 各自导入它。最初的 `names.gr` 可以留下，编译时只会加载指定入口及其依赖。

### roster.gr

```gora
import dict "std/dict"

pub type Summary { count: int, first: string }

pub summarize(line): result[Summary, string] => {
    let~ seen = dict.new()
    loop part in split(line, ",") {
        let name = trim(part)
        if name != "" {
            seen[name] = true
        }
    }
    let names = dict.keys(seen)
    if len(names) == 0 {
        ret err("empty roster")
    }
    ret ok(Summary(len(names), names[0]))
}
```

**为什么用字典？** 每个名字占一个键。再次写入 `Ada` 会覆盖原值，键仍留在首次插入的位置。`dict.keys` 给出按这个顺序排列的键快照，所以即使报名顺序与字母顺序不同，`names[0]` 也始终是第一位报名者。取下标之前先检查空名单。

**哪里允许修改？** `seen` 要反复写入，所以用 `let~`。`name` 和 `names` 只在创建时赋值，用普通 `let`。数组和字典按值使用，先把容器绑定给另一个名字，再修改本地可变副本，原来的值保持不变。

**哪些信息写进了类型？** `Summary` 是有名字的记录。`count` 必须是有符号 64 位整数，`first` 必须是字符串。`Summary(3, "Ada")` 按声明顺序构造，也可以写成 `Summary { first: "Ada", count: 3 }`。相同字段的另一个命名类型有独立的类型身份。

如果还想返回所有报名者，从 2.6 起可以把字段 `names: [string]` 加到记录中，构造时传入 `dict.keys(seen)`。只返回名单的函数可声明 `result[[string], string]`，成功时用 `ok(names)`。参见[批量采样](EXAMPLES.md#批量采样)中从文件读取数组并返回记录的完整程序。

如果一次整理多份名单，2.7 可以用 `[Summary]` 表示一组摘要。`[Summary(3, "Ada"), Summary(1, "梅")]` 就包含两份摘要。参见[按行采样](EXAMPLES.md#按行采样)怎样在返回值和字段里使用记录数组。

**失败时返回什么？** `result[Summary, string]` 约定成功时携带一份摘要，失败时携带字符串。空名单是调用者能处理的业务错误。`none` 表示值缺失，例如字典中不存在的键。它和 `err(...)` 用途不同。

如果要提示哪一项为空，2.8 可以在[带下标的循环](spec/01-language.md#带下标的循环)中同时取得位置和名字。`loop i, name in split(line, ",")` 的 `i` 从 0 开始。向用户显示第几项时用 `i + 1`。保留所有问题的做法见[库存预检](EXAMPLES.md#库存预检)。

如果还想按首次报名的顺序统计每个人出现几次，2.9 可以将循环里的 `seen[name] = true` 换成 `seen[name] = dict.get_or(seen, name, 0) + 1`。结束后用 `len(seen)` 取不同名字的总数，用 `loop name, count in seen { print(name, count) }` 逐个输出。完整代码见[遍历字典](spec/01-language.md#遍历字典)。

若想按出现次数排列名字，2.10 可以先按字典顺序把姓名和次数分别加入两个数组，再用 `sort.indices_desc(counts)` 取得[排序后的下标](spec/01-language.md#按排序后的下标遍历)。次数相同的人会保持首次报名的顺序。

## 命令行入口

### report.gr

```gora
import roster "roster.gr"

main() => {
    let input = args()
    if len(input) != 1 {
        print("usage: report names")
        exit(2)
    }
    roster.summarize(input[0]) ? {
        ok(summary) => {
            print(summary.count, summary.first)
        }
        err(reason) => {
            print(reason)
            exit(1)
        }
    }
}
```

`import` 写在其他声明之前。`roster` 是当前文件选择的别名，路径相对写下导入的文件解析。`pub` 让其他文件可以使用 `Summary` 和 `summarize`。标准库通过 `std/` 路径导入，本地库使用以 `.gr` 结尾的相对路径。

`?` 对左侧调用求值一次，根据结果只执行一个分支。两个分支都必须写出，`summary` 和 `reason` 只在各自分支内可见。这样，库只负责判断名单，入口决定打印什么、以什么状态退出。

```sh
./gorac check report.gr
./gorac run report.gr -- " Ada, 梅, Ada, ,Lin "
```

`--` 后面的参数交给程序。引号把整行保留为一个参数，`args()` 不包含程序名。

| 传给程序的参数 | 标准输出 | 退出码 |
| --- | --- | --- |
| `" Ada, 梅, Ada, ,Lin "` | `3 Ada` | 0 |
| `"梅,Ada,梅"` | `2 梅` | 0 |
| `" , , "` | `empty roster` | 1 |
| 不传参数 | `usage: report names` | 2 |

要保留工具，执行 `./gorac build report.gr -o report`，再运行 `./report "梅,Ada,梅"`。Windows 使用 `-o report.exe` 和 `.\report.exe`。直接执行生成的程序时省略 `--`。

## HTTP 入口

### server.gr

```gora
import roster "roster.gr"

app 8080 {
    GET "/roster/:line" (req) => {
        roster.summarize(req.line) ? {
            ok(summary) => ret 200 summary
            err(reason) => ret 400 { error: reason }
        }
    }
}
```

这里用 `app` 作为服务入口。`:line` 匹配一个路径段，`req.line` 是解码后的字符串。路由中的 `ret` 同时给出状态码和响应内容。返回命名记录时，JSON 保留字段名，省略类型名。

在第一个终端执行 `./gorac dev server.gr`。看到 `serving` 后，在第二个终端运行以下命令。Windows 可使用 `curl.exe`。

```sh
curl -i "http://127.0.0.1:8080/roster/Ada%2CLin%2CAda"
curl -i "http://127.0.0.1:8080/roster/%2C%2C"
```

`%2C` 是逗号。第一次请求返回 HTTP 200 和 `{"count":2,"first":"Ada"}`。第二次只传入两个逗号，返回 HTTP 400 和 `{"error":"empty roster"}`。按 Ctrl+C 停止服务。示例只使用虚构名字，真实名单不宜放进会被记录的 URL。

两个入口都调用同一个 `summarize`。试着在库里将 `trim(part)` 换成 `lower(trim(part))`，再分别传入 `Ada,ada`。两个入口应当都从两人变成一人，第一项也变为 `ada`。`dev` 会监视导入文件，命令行工具则需重新执行 `run` 或 `build`。

## 编译与运行

```text
入口 .gr 和导入的模块
    ↓ 解析、名称解析与语义检查
Gora IR                     gorac ir
    ↓ 生成宿主代码
LLVM IR                     gorac emit
    ↓ Clang 与系统链接器
本机可执行文件               gorac build
```

[编译器](../examples/gorac.gr)本身用 Gora 编写，也能[重建自己](guides/llvm.md#自举编译器)。运行 `version`、`fmt`、`check`、`ir` 或 `emit` 不需要启动 Clang。`run` 先构建，再执行临时程序。普通应用构建后可以在兼容系统上独立运行。

### 检查通过能保证什么

`check` 会检查导入、名字、参数个数、分支以及已知的类型约束。把 `seen` 的声明从 `let~` 改成 `let`，再次检查 `report.gr`，编译器就会报出 E013，指出库中对不可变变量的写入。用 `./gorac --lang=zh check report.gr` 可以查看中文诊断。改回 `let~` 后再继续。

从 2.1 起，可以运行 `./gorac check --warn-types report.gr` 试用[跨函数类型警告](spec/02-compiler.md#可选类型警告)。遇到 W001 时，先查看调用传入的值，再根据第二行找到要求该类型的操作。已发布的 v2.0.0 仍使用普通 `check`。

Gora 只在部分位置支持类型标注。上例的 `line` 没有参数类型标注，`result` 约束的是返回结果。依赖动态实参的操作仍可能在运行时失败。处理外部输入时，先检查长度、字段和值，再取下标或做运算。可预期的失败用 `ok` 和 `err` 交给调用者。

## 适用范围

| 想做的事 | 现有能力与边界 | 继续阅读 |
| --- | --- | --- |
| 文本处理与文件工具 | 按码点处理字符串，按行或整文件读写 UTF-8，文件操作有容量上限 | [命令行与文件](guides/cli.md) |
| 多文件程序 | 支持本地模块、记录和容器。2.2 可用 `pkg/` 导入已声明的依赖，支持 Git 版本锁定与离线测试 | [模块与容器](guides/modules.md) · [项目与依赖](guides/projects.md) |
| JSON 服务 | 可声明 GET、POST 路由。`go` 和 `chan()` 的生命周期限于请求，服务未内置 TLS | [请求与通道](guides/http.md) |
| 网页与静态站点 | 视图、布局、组件与公开资源在构建时读入。资源变动后需要重建 | [站点指南](guides/site.md) |

想逐项练习，可以从[语法教程](SYNTAX.md)开始。需要精确判断某段代码是否合法，请查[语言规范](spec/01-language.md)、[命令与诊断](spec/02-compiler.md)和[兼容规则](spec/04-compatibility.md)。
