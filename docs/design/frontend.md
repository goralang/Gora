# v0.9.0 设计与验收 · 用 Gora 实现编译器前端

> 这是 v0.9.0 的设计记录。现行示例见[前端指南](../guides/frontend.md)，LLVM 迁移进度见[开发计划](../../ROADMAP.md)。

[v0.9.0 源码](https://github.com/goralang/Gora/tree/v0.9.0)包含用 Gora 编写的前端。 [实验性前端](../../examples/frontend.gr)可输出命令行入口、HTTP 服务和库文件的词法单元、语法树或首个诊断，命令见[示例指南](../EXAMPLES.md)。

前端是用 Gora 写的多文件命令行工具。给它一份 `.gr` 源码，它能独立输出编译器使用的词法单元、解析后的抽象语法树（AST）或首个前端错误。自动检查逐文件解析工具自身源码，与 Go 版逐项对照。

这一步把词法和语法分析迁到 Gora。该版本的正式 `gorac` 和发布流程使用 Go 版。模块加载、名称解析、类型检查、求值和代码生成仍由原编译器承担。能解析自身源码只证明前端可用，编译自身、连续重建和移除 Go 运行时各有[独立的验收条件](bootstrap.md)。

## 交付物与边界

[命令行入口](../../examples/frontend.gr)负责参数、文件和诊断。[扫描模块](../../examples/frontend/scan.gr)通过 `../gorafmt/lexer.gr` 复用[扫描器](../../examples/gorafmt/lexer.gr)，保留词法单元的种类、原文和完整位置，供后续解析使用。[输出模块](../../examples/frontend/output.gr)负责 JSON 转义、大小检查和拼接。所有依赖均位于入口目录 `examples/` 内，符合[本地导入规则](../spec/01-language.md)。保持 `gorafmt`、`tokens --restore` 和 `gorac fmt` 的现有行为。

| 调用与进度 | 成功输出 | v0.8.0 对照入口 |
| --- | --- | --- |
| 已实现 `frontend --tokens FILE.gr` | 按顺序排列的 `[原文, 起始字节]` 数组，包含 EOF | [`lexer.Scan`](https://github.com/goralang/Gora/blob/v0.8.0/internal/lexer/lexer.go) |
| 已实现 `frontend --ast FILE.gr` | 命令行入口或 HTTP 服务的语法树，根为 `App` | [`parser.Parse`](https://github.com/goralang/Gora/blob/v0.8.0/internal/parser/parser.go) |
| 已实现 `frontend --ast --library FILE.gr` | 库文件的语法树，根为 `Module` | [`parser.ParseLibrary(source, 0)`](https://github.com/goralang/Gora/blob/v0.8.0/internal/parser/parser.go) |

- 单次只读一个 UTF-8 普通文件。成功时标准输出为一个 JSON 值及末尾 LF，标准错误为空，退出 0。只在完整结果通过检查后输出。文件或源码错误退出 1，参数错误退出 2，均只写标准错误，输入文件保持原样。
- 对照范围止于单文件解析完成。库文件采用文件内偏移。禁止根据解析失败自动切换入口与库。`parser.Formatting` 会尝试另一套语法，`gorac check` 还会加载依赖并做语义检查，两者都不适合作为 AST 基准。
- 不读取被分析文件引用的模块、模板或静态资源，不执行其中的用户代码。`import m "missing.gr" main()=>{}` 和 `main()=>{print(missing)}` 均应建树成功。导入缺失和名称未定义继续由后续阶段报告。
- 工具运行时只使用 Gora 模块和通用标准库。Go 版扫描器、解析器与对照代码只用于测试。构建仍需 Go，程序内含 Go 运行时。

## P0 已实现 · 对齐词法单元与位置

`--tokens` 直接调用 `lexer.scan`，跳过 `space` 和 `comment`，保留其他片段的原文与起始字节。源字符串保留引号与转义拼写。EOF 原文为空，偏移等于输入总字节数。Go 版只有 `Text` 和 `Offset` 两个字段，种类、结束偏移与行列另用固定样例核对。

在 v0.9.0 源码仓库根目录对照两个工具。第一条 `go run` 命令保留注释和换行，第二条从 `main` 开始输出。

```sh
work=$(mktemp -d)
printf '// 中😀\r\nmain()=>{}' > "$work/input.gr"
go run ./cmd/gorac run examples/gorafmt/tokens.gr -- "$work/input.gr"
go run ./cmd/gorac run examples/frontend.gr -- --tokens "$work/input.gr"
```

以下输入中 `\r\n` 表示实际的 CRLF，末尾没有换行。

```text
// 中😀\r\nmain()=>{}
```

`frontend --tokens` 输出以下 JSON。

```json
[["main",12],["(",16],[")",17],["=>",18],["{",20],["}",21],["",22]]
```

`main` 在第 2 行第 1 列，EOF 在第 2 行第 11 列。列按 Unicode 码点从 1 起算。空文件只输出 `[["",0]]`。另测制表符、组合字符、字符串中的 `//`、`< -` 与 `<-`、非法转义和未闭合字符串。

**验收。** 在 [v0.8.0 示例集](https://github.com/goralang/Gora/tree/v0.8.0/examples)的 35 份源码上逐项比较。实测 21 个入口、14 个库，共 13,239 个词法单元，含 35 个 EOF。最多的是 [grammar.gr](../../examples/gorafmt/grammar.gr)，共 3,035 个。总数用于复核基线，测试仍须逐文件核对原文与偏移。新增文件随[示例清单](https://github.com/goralang/Gora/blob/v0.8.0/scripts/example_files.py)进入测试，不能把历史数量当作当前清单上限。

### P0 验收结果

运行 `go test ./cmd/gorac -run 'TestGora(FrontendTokens|Lexer)' -count=1`。[前端对照测试](https://github.com/goralang/Gora/blob/main/cmd/gorac/frontend_test.go)与[扫描器测试](https://github.com/goralang/Gora/blob/main/cmd/gorac/lexer_test.go)共用输入，分别核对编译器词法单元和保留空白、注释的完整片段。P0 共验证 38 份源码（22 个入口、16 个库），包含前端自己的 3 份源码。13,811 个词法单元的原文和起始字节与 Go 版逐项一致。重复运行的 JSON 字节一致。

- 扫描先于过滤，空白和注释计入 131,072 个片段的上限，EOF 不计入。输入最多 16 MiB，单个片段最多 8 MiB。
- JSON 总长最多 16 MiB，包含引号、转义、偏移、分隔符和末尾 LF。检查每一对加入后的大小，超限时报告 E018，指向首个放不下的片段，标准输出为空。测试覆盖恰好达到上限和加入 EOF 时超限。超长词法单元转义后可能占据几乎全部预算，因此大于 8 MiB 的输出对单独拼接，避免数组槽位额外占用预算。
- 在 Linux amd64 上通过 `python3 scripts/check.py --race` 和 `python3 scripts/package.py --native`。从解压包离线构建，在清空 `PATH` 的环境中核对中文、表情、CRLF、EOF 和非法字符。P1 增加了两种 AST 模式的离线测试，P3 已将检查扩展到解压包内的全部示例源码。

## P1 已实现 · 构建命令行入口和库的语法树

[解析模块](../../examples/frontend/parser.gr)接收已过滤的词法单元和库模式标志。`parser.parse(ts, library)` 返回 `ok(nodes)` 或 `err(diagnostic)`。它与 `gorafmt` 共用[语法检查](../../examples/gorafmt/syntax.gr)，固定解析模式，并要求命令行入口声明 `main`。`gorafmt` 继续允许尝试另一种语法。服务声明的处理见下方 P2。

1. [索引模块](../../examples/frontend/tree.gr)用显式栈配对括号，记录每一级可见的比较、加减、乘除取余运算符的最右位置。[表达式模块](../../examples/frontend/expr.gr)在当前区间选最低优先级的最右运算符为根，因此同级运算左结合。跳过整组括号时，内部逗号不会分隔外层参数。
2. [声明模块](../../examples/frontend/declarations.gr)按导入、类型、函数和全局绑定分组。[语句模块](../../examples/frontend/statements.gr)区分声明与赋值、数组追加与下标写入、分支、循环、结果匹配及返回。表达式函数生成隐式返回，其位置取表达式根节点的位置。
3. 解析器按层展开待处理的词法单元区间。`nodes[0]` 是根，节点的 `kind` 和 `edge` 表示节点种类和父节点中的字段，`parent` 是父节点编号，`properties` 交替保存标量字段名与值。直接子节点占用 `[first, first + count)`。对象引用和列表顺序由编号表达，避免把整棵子树重复复制进容器。
4. [输出模块](../../examples/frontend/output.gr)利用父子编号按深度优先顺序写出 JSON。树的深度不占用 Gora 函数调用栈。输出上限为 16 MiB，包含最后的 LF。超限报告 E018。运行时的累计迭代上限仍然有效。

### 如何比较两棵树

以 [v0.8.0 的 ast 定义](https://github.com/goralang/Gora/blob/v0.8.0/internal/ast/ast.go)为准，在测试侧把 Go 解析结果投影为 JSON。双方解析 JSON 后比较结构，报告第一个不同的字段路径、期望值和实测值。同一工具重复运行的输出字节应稳定。以下规则只用于前端测试，不承诺跨版本 AST 接口。

- 沿用 Go 结构体字段名，`App` 内嵌的 `Module` 字段展开到根。按各字段原有顺序保留列表，特别是参数、对象字段、语句和匹配分支。不同类别的声明沿用 Go 的分组，不能按名称重新排序。
- 保留语法字段、标志和解析器已有的位置，包括值为 0 的偏移。省略空指针和 nil 切片，保留已创建的空数组。`f`、`f()`、`[]` 和 `{}` 要能通过 `Text`、`Args`、`Elements`、`Fields` 区分。字符串表达式保留 `Text` 原文，导入路径等已由解析器解码的字段比较实际值。
- 删除加载或检查阶段填入的 `Module.Path/ID/Builtins`、`Import.Target`、`TypeField.Resolved`、`Function.Signature`、`Expr.Target/Builtin`、`App.Libraries/Runtime/MainFallsThrough` 和 `Route.Concurrent`。不输出地址、内部节点编号、绝对工作目录或时间戳。保留解析器生成的路由模式、路径参数与规范化来源。

以 `main()=>{let x=1+2*3}` 为例，以下路径从 `App` 根开始，索引从 0 起算。

| 字段 | 预期结果 |
| --- | --- |
| `Functions[0].Name`、`Offset` | `main`，0 |
| `Functions[0].Body.End` | 20，即右花括号的起始字节 |
| `Functions[0].Body.Statements[0]` | `Declare=true`，`Name=x`，`Offset=13`，定位到变量名 |
| 该语句的 `Value` | 根为 `+`，偏移 16。左侧为 `1`，右侧为偏移 18 的 `*`，两个操作数依次为 `2`、`3` |

### P1 验收结果

运行 `go test ./cmd/gorac -run TestGoraFrontendAST -count=1`。[对照测试](https://github.com/goralang/Gora/blob/main/cmd/gorac/frontend_ast_test.go)从同一份 UTF-8 源码分别取得 Go 与 Gora 版的结果，逐字段比较，另核对重复执行的输出字节。测试覆盖左结合与优先级、空参数和空容器、模块调用和成员访问、切片、省略端点、下标写入、匹配分支顺序及深度边界。

- P1 的 43 份源码中，14 个命令行入口和 21 个库的 AST 逐项一致，包括前端自己的入口和 7 个模块。其余 8 个服务入口在 P2 加入 AST 对照。全部 43 份源码仍通过词法与格式化回归。
- 已保留两个偏移和语法角色的回归用例。`f()=>({})` 的隐式返回定位到 `{`。`(<-c)?{ok(x)=>ret x err(e)=>ret e}` 的左侧是接收表达式，整条语句为结果匹配。
- `python3 scripts/check.py --race` 和 `python3 scripts/package.py --native` 在 Linux amd64 通过。[独立运行测试](https://github.com/goralang/Gora/blob/main/scripts/check_frontend.py)在空 `PATH` 下验证入口与库的正例、模式用错时的 E076 和输入不变。完整测量与分发对照见 P3。

## P2 已实现 · 服务语法树和首个诊断

[服务模块](../../examples/frontend/service.gr)把 `view`、`layout`、`component` 声明放入 `Views`。`app` 的端口、路由、静态目录和 CORS 来源分别写入 `Port`、`Routes`、`Statics` 和 `Origins`，各数组保留声明顺序。无需启动服务或读取模板与静态资源。

- 路径先解码再生成模式。根路径对应 `GET /{$}`，`GET "/u/:id/p/:slug"` 对应 `GET /u/{id}/p/{slug}` 和 `Params=["id","slug"]`。静态目录 `"/assets"` 对应 `GET /assets/{file...}`。复用[服务规则](../../examples/gorafmt/service.gr)检查字面量、重复路径和冲突，边界见 [Go 路由测试](https://github.com/goralang/Gora/blob/v0.8.0/internal/parser/routes_test.go)。
- 来源按协议、主机和端口规范化。例如 `HTTPS://Example.COM:443` 保存为 `https://example.com`。IPv6 使用小写十六进制，压缩最长的连续零组，等长时取第一段，单个零组不压缩。等价来源重复声明报 E052。
- 路由的 `ret` 记录状态码和响应值。`ret 200 view home` 与 `ret 200 html "hi"` 没有显式数据时，`Value.Fields` 为空数组，偏移指向视图名或 HTML 字符串。`view(x)` 和 `html()` 仍按函数调用处理。路由体与函数体共用通道收发、关闭、`go` 块和结果匹配的语句节点。

词法分析先扫描完整文件，再进入语法分析。对照测试对错误输入同时运行 `--tokens` 和相应的 AST 模式，核对首个错误的阶段、错误码、文件内起始字节和行列。工具使用 `[E003] input.gr:1:21 [25, 25)` 的显示格式。Go 诊断没有统一的结束字节，范围终点用固定样例检查。文案翻译不影响判定。

| 模式 | 输入（末尾无换行） | 预期结果 |
| --- | --- | --- |
| 入口 | `pub f(x)=>x+2*3` | E076，字节 0。同一输入按库解析成功 |
| 库 | `main()=>{}` | E076，字节 0。同一输入按入口解析成功 |
| 入口 | `main()=>{print("中😀") @}` | 词法 E001，字节 26，第 1 行第 22 列 |
| 入口 | `main()=>{print("中😀")` | 语法 E003，EOF 字节 25，第 1 行第 21 列 |
| 入口 | `main()=>{let x=01}` | 语法 E004，字节 15。词法阶段接受 `01` |
| 库 | `f(x,x)=>x` | E012，字节 4 |
| 入口 | `app 0{}` | E006，字节 4 |
| 入口 | `app 80{GET "/"=>{}GET "/"=>{}}` | E009，字节 22，定位到第二个路径 |

### P2 验收结果

- 按示例清单对照了 v0.8.0 的 35 份源码和 P2 的 44 份源码。当前 14 个命令行入口、8 个服务入口和 22 个库的 AST 均与 Go 版逐字段一致，包括前端自己的入口和 8 个模块。在空 `PATH` 下重复执行，输出字节一致。
- `go test ./cmd/gorac -run TestGoraFrontendAST -count=1` 覆盖截断、缺分隔符、重复字段、路径冲突、非法来源和深度边界。`main()=>{let x=` 后接 255 对包围 `1` 的圆括号再接 `}` 成功，改为 256 对时报 E018，起始字节 271。`main()=>{let =1 @}` 先报告 `@` 的词法错误 E001。另用固定样例核对 UTF-8、EOF、重复路径和深度错误的完整字节范围。
- Linux amd64 上通过 `python3 scripts/check.py --race` 和 `python3 scripts/package.py --native`。解压包离线构建前端后，[独立运行测试](https://github.com/goralang/Gora/blob/main/scripts/check_frontend.py)在空 `PATH` 下核对服务 AST 和重复路由的 E009，验证失败时标准输出为空，输入不变。

## P3 已实现 · 自身源码、性能与分发

### 全量对照和离线验收

- `python3 scripts/check.py --race` 运行 Go 测试，并按[示例清单](https://github.com/goralang/Gora/blob/main/scripts/example_files.py)分别调用 `--tokens` 和 `--ast`。仅库文件追加 `--library`。本轮覆盖 22 个入口和 22 个库，包括前端入口、8 个专用模块及 5 个从 `gorafmt` 复用的模块。共核对 19,987 个词法单元和 12,875 个 AST 对象。
- [对照程序](https://github.com/goralang/Gora/blob/main/internal/frontendtest/verify/main.go)读取同一份源码及工具输出的两行 JSON，调用 Go 版扫描器和相应的解析入口。它与 `go test` 复用[逐字段比较](https://github.com/goralang/Gora/blob/main/internal/frontendtest/compare.go)，失败时报告文件、模式及首个不同的词法单元或字段路径。比较器的反例覆盖偏移变动、缺少 EOF、漏字段、多余空数组、布尔值变成数字和不完整的行。确认差异时应保留最小输入、模式、期望与实测值，修复后再验收。
- `python3 scripts/package.py --native` 在 Linux amd64 上通过。用解压包的 `gorac` 和源码在包外离线构建前端，再切换目录，清空工具进程的 `PATH`，对解压出的 44 份源码重复上述检查。测试机单独构建 Go 对照程序，它不进入发布包。固定反例还检查错误优先级、字节范围、退出码、标准错误、标准输出为空及输入不变。
- [CI](https://github.com/goralang/Gora/blob/main/.github/workflows/ci.yml)沿用 Linux、macOS、Windows 的原生检查和解压测试。本轮实测平台为 Linux amd64，其余平台结果以对应提交的 CI 为准。[发布流程](../RELEASING.md)仍用 Go 版构建正式编译器。

### 开销与复测

在安装了 GNU time 的 Linux 上，从仓库根目录运行 `python3 scripts/bench_frontend.py`。[测量脚本](https://github.com/goralang/Gora/blob/main/scripts/bench_frontend.py)和[格式化器测量](gorafmt.md#开销与复测)共用输入生成和计时方法。多行程序在 `main()=>{` 和 `}` 之间重复 `print("中😀")`，每行以 LF 结束。同字节数的单行注释使用 `//` 加 ASCII `x` 填满，无末尾换行，按空库解析。长表达式是 4,096 个 `1` 连加，嵌套块是在 `main` 内写 255 层 `if true{…}`。

以下数据来自 `4a7aa71`，gorac v0.9.0-dev，Go `go1.27.5-X:nodwarf5`，Linux amd64。先与 Go 版逐项校对，再分别预热一次、测量五次，每次核对输出字节。词法单元数含 EOF，节点数为投影后的 JSON 对象数，含根对象，不计数组和标量。输出字节数含末尾 LF。最后两列按**耗时中位数（毫秒） / 最高峰值常驻内存（KiB）**列出。耗时用 `time.perf_counter` 计量，包含进程启动、文件读取与 JSON 输出。内存用 `/usr/bin/time -f %M` 采集。构建与 Go 对照不计入耗时。

| 输入 | 源码字节 | 词法单元 | AST 节点 | 词法输出字节 | AST 输出字节 | `--tokens` | `--ast` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,024 行语句 | 17,420 | 4,103 | 3,075 | 60,952 | 288,953 | 20.2 / 15,364 | 84.2 / 23,684 |
| 4,096 行语句 | 69,644 | 16,391 | 12,291 | 251,416 | 1,161,401 | 75.9 / 39,172 | 332.8 / 68,868 |
| 16,384 行语句 | 278,540 | 65,543 | 49,155 | 1,055,283 | 4,682,700 | 286.3 / 121,476 | 1,125.8 / 285,700 |
| 单行注释 | 17,420 | 1 | 1 | 13 | 3 | 5.8 / 8,912 | 5.6 / 9,348 |
| 单行注释 | 69,644 | 1 | 1 | 13 | 3 | 16.1 / 11,728 | 16.5 / 12,036 |
| 单行注释 | 278,540 | 1 | 1 | 14 | 3 | 62.8 / 13,016 | 58.6 / 13,128 |
| 4,096 项连加 | 8,207 | 8,201 | 8,195 | 89,126 | 781,335 | 27.5 / 20,432 | 194.0 / 43,780 |
| 255 层条件块 | 2,305 | 1,027 | 1,278 | 11,901 | 60,751 | 5.4 / 8,964 | 30.4 / 13,584 |

最大多行样例建树并输出约需 1.13 秒，峰值常驻内存约 279 MiB。同样字节数的单行注释只产生 EOF 和空模块。估算工具开销时应同时考虑词法单元、节点和输出规模。这些测量供后续版本复测，CI 不设耗时门槛。

### 资源边界

- **工具迭代预算。** `49fe936` 对上述重复打印样例最多成功解析 21,274 行。第 21,275 行使 `--ast` 耗尽累计迭代预算，退出 1，报告 `Gora runtime error: invalid value or resource limit exceeded`，标准输出为空。`4a7aa71` 对仅需压入两条规则的语法分支直接入栈，空列表和只有一个词法单元的列表跳过分隔符搜索。运行时限制保持不变。
- **扫描片段上限。** 测量脚本最后检查同一组输入的相邻边界。每行贡献 5 个片段，函数外壳共 8 个，空白参与计数，EOF 不计。26,212 行能完整输出 104,855 个词法单元和 78,639 个 AST 对象并通过 Go 对照。26,213 行产生 131,073 个片段，超过 131,072 个的限制。两种模式均退出 1，报告 `[E018] bench.gr:26215:2 [445632, 445633)`，标准输出为空。这是该输入形式的边界，其他语法组合仍可能先触及运行预算或 16 MiB 输出限制。
- **被分析程序的语法深度。** 255 层条件块加上入口函数体可成功解析。增加到 256 层时，`--tokens` 仍成功，`--ast` 与 Go 版均在第 256 个 `if` 报 E018，起始字节为 2,049。长串同级加法按左结合解析，4,096 项连加可完整输出。

这些语法、诊断与回归样例是 [v1.0.0 兼容规则](../spec/04-compatibility.md)的依据。JSON 字段尚未承诺跨版本兼容。此后实现的语义分析和编译器自举见[自举方案](bootstrap.md)。
