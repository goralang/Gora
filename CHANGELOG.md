# 变更记录

各条目描述对应版本的行为。已发布版本的标题链接到保留的源码标签。v2.0.0 正式发布时将结束旧版维护并清理旧 Release，详见[迁移指南](docs/MIGRATING.md)和[开发计划](ROADMAP.md)。

## v1.9.0 · 未发布

- [独立包](docs/guides/llvm.md)用 Gora 实现命令行驱动。默认生成 LLVM IR，调用 Clang 链接，支持 `version`、`fmt`、`check`、`ir`、`emit`、`build`、`run` 和 `dev`。旧源码入口保留到 v2.0.0。
- 开发服务仅监听回环地址。模块、模板或资源改变后自动重建，编译失败保留上一次成功启动的服务。构建输出避开源文件、依赖及资源的硬链接。
- 六个目标分别从固定 LLVM 引导材料重建和打包，解压后核对工具行为、拒绝损坏副本并离线恢复。[迁移清单](docs/MIGRATING.md)列出参数、IR、包布局和依赖的变化。

## v1.8.0 · 未发布

- 引导编译器和 Gora 版的 [LLVM 后端](docs/guides/llvm.md#服务与站点)支持 HTTP 路由、请求 JSON、CORS、请求内任务和无缓冲通道，可运行全部 23 个示例。默认后端与 `dev` 仍使用 Go。
- 视图支持布局、组件、条件、列表和上下文转义。模板和二进制资源嵌入程序，静态文件支持 HEAD 和单段、多段范围请求。
- [自举验收](docs/TESTING.md#归档验证)增加 8 个独立服务的真实请求，对照两版 LLVM 生成器的响应，检查无效输入、超时、断连、取消与恢复。

## v1.7.0 · 未发布

- [LLVM 后端](docs/guides/llvm.md)可构建 `gorac.gr`、前端、格式化器和其余命令行示例。支持参数、标准输出与错误流、文件和目录、JSON 编码与字符串解码、模板渲染及二进制资源读取。
- LLVM 构建的编译器可以分析服务源码并执行静态求值。LLVM 生成服务程序仍报 E089，1.x 的默认后端保持 Go。
- [候选验收](docs/TESTING.md#归档验证)加入 LLVM 三代重建、复编和跨平台比对。Gora 版在 macOS 输出 LLVM IR 时使用 `--target=darwin`，Windows 使用 `--target=windows`。

## v1.6.0 · 未发布

- 两版编译器的 [LLVM 后端](docs/guides/llvm.md)支持 UTF-8 字符串、码点索引和遍历、字节边界、切片及文本标准库。
- 支持嵌套数组、追加和替换、有序字典、匿名对象、命名记录、字段、`result` 和匹配。写入共享容器时保留旧快照。
- 引入引用计数和异常退出清理，核对跨模块类型身份、内存回收、输出和资源边界。归档加入 `internal/llvm/values.ll`，自举编译器请配合同版运行时。
- 默认为 Go。LLVM 仍需 Clang 构建，命令行参数、文件系统、JSON 编解码、HTTP 和 LLVM 自举留待后续版本。

## v1.5.0 · 候选已验收，未发布

- 增加[目标无关的 Gora IR](docs/design/ir.md)。Go 版与 Gora 版编译器先生成中间表示，再交给 Go 或 C++17 后端。默认后端和语言语义保持不变。
- Go 版新增 `gorac ir FILE.gr`，以 JSON 输出已校验的模块、指令、路由与资源。`check` 无需生成目标源码。
- 增加实验性 [LLVM 后端](docs/guides/llvm.md)。支持 int64 算术、比较、函数调用、分支和数组循环，能直接生成 LLVM IR，通过 Clang 构建和运行。新增双语诊断 E089，默认 Go 和原生 C++17 路径保持兼容。
- 补充 IR 校验反例、跨目录确定性、序列化往返和双后端复编测试。

## v1.4.0 · 已验收，未发布

- [实验性原生后端](docs/guides/native.md#原生-http-服务)新增 HTTP 服务。Go 版和 Gora 版编译器都能生成含网络运行时的 C++17 源码。默认后端保持 Go。
- 支持 GET、HEAD、POST、路径参数、按需读取 JSON、JSON 与 HTML 响应、CORS 预检。限制请求头、正文和并发连接处理数。
- 原生请求内任务支持无缓冲通道、发送快照、关闭与遍历、等待超时和响应前回收。
- 支持布局、组件、条件、列表与上下文转义。静态站点嵌入公开资源，支持 HEAD 和字节范围请求。
- 原生自举验收扩展到全部 23 个示例，覆盖 8 个 HTTP 服务和原生模式的双语诊断。

## [v1.3.0](https://github.com/goralang/Gora/tree/v1.3.0) · 2026-12-21

- 新增实验性[原生后端](docs/guides/native.md)。命令行程序可用 `--backend=native` 检查、导出 C++17 源码、构建和运行。默认 Go 后端和现有命令保持兼容。
- [Gora 版编译器](examples/gorac.gr)可直接生成 C++，在只提供 Gora 源码和原生运行时的目录中连续重建。新增受限文件读取、静态资源遍历、JSON 编码、单个 JSON 字符串解码和受限模板渲染。
- 新增双语诊断 E088。未支持的功能在构建前报告源码位置，不自动回退。
- 新增隔离工具链测试，覆盖多文件类型索引、UTF-8 定位、快照、资源边界、格式化和前端对照。
- [六平台验收](https://github.com/goralang/Gora/actions/runs/50721425124)通过。Go 和原生后端分别完成三代自举与复编，各自生成的第二代、第三代和复编源码逐字节相同。Go 后端覆盖全部 23 个示例。

## [v1.2.0](https://github.com/goralang/Gora/tree/v1.2.0) · 2026-12-21

- [Gora 版编译器](docs/guides/bootstrap.md)在 Go 后端上连续编译自身。Stage 3 再次生成自身源码，验收要求它与 G2、G3 逐字节相同。
- 新增中英文首错、外部模板位置和声明来源。表达式、语句块与类型依赖改用显式栈，分段生成大文件的 Go 字面量，核对深度、容量及超限诊断。
- [干净重建和回退演练](docs/guides/bootstrap.md#干净重建与回退)从保留的 Go 源码开始，注入差异并验证拒绝后，在另一套空缓存中恢复工具链。默认命令和发布包仍使用 Go 实现。
- [正式归档](https://github.com/goralang/Gora/actions/runs/50714299407)在 Linux、macOS 和 Windows 的 amd64 与 arm64 环境通过原生重建。六个平台的 G2、G3 摘要一致，覆盖全部 23 个示例和每代 98 个双语诊断反例。

## [v1.1.0](https://github.com/goralang/Gora/tree/v1.1.0) · 2026-12-21

- 新增[用 Gora 编写的实验性编译器](docs/guides/bootstrap.md)。支持检查多文件程序、生成 Go 源码和编译自身，归档附带所需的运行时源码。
- Gora 版支持请求内并发与通道、视图和布局、组件、CORS、静态资源。使用显式调用栈计算服务初值、端口和静态响应。默认编译器保持不变。
- 新增[命令行文件与数据接口](docs/spec/01-language.md#工具程序的文件和数据接口v110)。构建本版实验编译器需使用 v1.1.0 的 Go 版引导。
- [候选包](https://github.com/goralang/Gora/actions/runs/50708564686)和[正式包](https://github.com/goralang/Gora/actions/runs/50709694270)均在六个平台原生重建至 Stage 3。各平台生成的 G2 和 G3 源码一致，全部 23 个示例和 69 个诊断反例通过。
- 按主题拆分示例指南，新增使用帮助、社区行为准则与安全报告流程。
- PR 按改动选择检查。候选包改为手动触发，正式标签和候选包共用六平台归档验证。
- [开发版本](docs/VERSIONING.md)在可用时包含提交哈希和工作区状态。新增 `--rc N` 与 `--print-version`，正式版本号和标签格式保持不变。

## [v1.0.0](https://github.com/goralang/Gora/tree/v1.0.0) · 2026-12-21

- 明确[自举核心语法、标准库接口和诊断兼容范围](docs/spec/04-compatibility.md)。源码检查和本机解压验收新增固定回归，核对多文件程序的输出与退出码，以及中英文首个诊断的错误码、文件和行列。
- 新增[候选归档验收](https://github.com/goralang/Gora/actions/runs/50697849433)，在 Linux、macOS 和 Windows 的 amd64、arm64 环境分别核验同一批开发包。正式包见[发布工作流](https://github.com/goralang/Gora/actions/runs/50698878943)。

## [v0.9.0](https://github.com/goralang/Gora/tree/v0.9.0) · 2026-12-21

- 本地检查和解压测试按示例清单逐文件比较 Go 与 Gora 的词法单元和语法树，覆盖前端自身。新增[开销测量与边界复测](docs/design/frontend.md#开销与复测)。减少常用语法规则和单元素列表的迭代开销后，重复打印样例可在扫描上限内完成建树。
- [实验性前端](docs/design/frontend.md)新增 `--ast` 和 `--ast --library`，分别输出入口和库的 JSON 语法树，保留同类声明的顺序与源码位置。工具已能解析自身源码。
- `--ast` 支持 [HTTP 服务](examples/frontend/service.gr)，保留视图、路由模式、路径参数、规范化的 CORS 来源、静态目录和响应。出现错误时只报告首个诊断，包含错误码、文件、行列和字节范围。
- 新增[用 Gora 编写的实验性前端](examples/frontend.gr)。`frontend --tokens FILE.gr` 输出包含原文和 UTF-8 起始字节偏移的 JSON 数组，跳过空白与注释，保留 EOF。用法及限制见[示例指南](docs/EXAMPLES.md)。正式 `gorac` 仍使用 Go 版前端。

## [v0.8.0](https://github.com/goralang/Gora/tree/v0.8.0) · 2026-12-20

- 新增[用 Gora 编写的独立格式化器](examples/gorafmt/main.gr)，支持单文件输出和 `--check`。输出前逐个复核词法单元与注释顺序，无需保存第二份片段数组。两种模式都不修改输入文件。
- 发布包附带 `gorafmt` 源码，支持用包内编译器和本机 Go 工具链离线构建。示例与解压检查均逐字节对照 `gorac fmt`，验证重复格式化结果。见[验收与测量记录](docs/design/gorafmt.md)。
- 新增[用 Gora 编写的词法器](examples/gorafmt/lexer.gr)和[词法查看工具](examples/gorafmt/tokens.gr)。支持原文还原与错误定位，`gorac fmt` 仍由原有实现负责。
- `std/text` 新增 `byte_slice(s, start, end)`，按 UTF-8 字节范围取出文本，拒绝切开码点的边界。
- `loop ch in text` 可以直接按 Unicode 码点遍历字符串，无需先拆分成数组。
- 新增命令行模块 `std/io`。`write_stdout` 和 `write_stderr` 原样写出字符串，不添加换行。新增[源码扫描示例](examples/source.gr)，验证原文、字节范围和行列。

## [v0.7.0](https://github.com/goralang/Gora/tree/v0.7.0) · 2026-12-20

- 新增内置模块 `std/dict`，可创建字符串键字典、检查键是否存在，并按首次写入顺序取键。缺键读取返回 `none`，可用 `dict.has` 区分缺键和显式存入的 `none`。
- 局部 `let~` 字典支持 `table[key] = value`，写入保留其他绑定的旧值。见[符号表示例](examples/dict.gr)。
- 数组和字典可嵌套并保存跨模块命名记录。支持 `xs[i] = value` 替换与 `xs[] = value` 追加，保留切片、循环、参数和通道快照。`push` 仍返回新数组。见[声明树示例](examples/tree.gr)。
- 容器嵌套最多 64 层，按展开内容检查重复引用。匿名响应字段支持嵌套数组和记录数组，请求 JSON 与模板列表沿用原有约束。
- 新增命令行标准库 `std/fs`。`fs.read_lines` 识别 LF 和 CRLF，`fs.write_lines` 在每个字符串后写入 LF，成功后才替换目标文件。HTTP 服务调用这两个接口时报 E044。
- 新增[类型索引工具](examples/symbols/main.gr)，按声明顺序写出类型和字段名。重复声明或语法错误会报告行列并保留已有索引。

## [v0.6.0](https://github.com/goralang/Gora/tree/v0.6.0) · 2026-12-20

- `check`、`emit`、`build` 和 `run` 支持显式导入本地 `.gr` 文件，通过别名调用 `pub` 函数。`fmt` 可单独格式化库。见[双文件示例](examples/modules.gr)。
- 缺失文件、重复或循环导入、私有函数访问等错误能定位到对应源码。`build -o` 会保护所有已加载的源码。
- `pub type` 支持跨模块共享命名类型、嵌套字段和 `result` 签名。类型按定义文件和声明名区分。E085、E086 分别检查不可用的导入类型与公开声明中的私有类型。见[三文件示例](examples/words.gr)。
- `gorac dev` 监听直接和间接依赖。库文件缺失或出错时保留上次可用服务，修复文件即可重新构建。
- 新增随编译器分发的 `std/text`，提供 `byte_len`、`rune_count` 和 `split`。标准库可离线使用，未知模块报告 E087。新增[多文件定位工具](examples/positions/main.gr)，与[单文件版](examples/positions.gr)共享位置及退出码测试。

## [v0.5.0](https://github.com/goralang/Gora/tree/v0.5.0) · 2026-12-20

- 命名类型支持可选的 `int`、`string`、`bool` 字段标注，可与未标注字段混用。两种构造方式的例子见 [fields.gr](examples/fields.gr)。原有字段声明和字符串错误继续可用。
- `gorac check` 对未知标注报告 E070，对已知的类型不匹配报告 E071。生成的服务和命令行工具在构造时校验动态值。
- 显式标注的字段可以嵌入其他命名类型，支持前向引用、链式读取和嵌套 JSON 响应。E072 会显示循环引用路径。
- 函数可声明 `: result[Token, Diagnostic]` 并返回结构化错误。`gorac check` 检查跨函数转发和两个匹配分支，新增 E073 至 E075。见[诊断示例](examples/diagnostics.gr)。
- 新增 `byte_len(text)` 计算字符串的 UTF-8 字节数。同名用户函数或构造器优先，`len`、字符串索引和切片继续按码点计算。[定位示例](examples/positions.gr) 从文件计算首个标识符、意外字符或文件结尾的字节范围和行列。

## [v0.4.0](https://github.com/goralang/Gora/tree/v0.4.0) · 2026-12-20

- 新增 `gorac dev examples/site.gr`。开发服务只绑定 `127.0.0.1`，入口、外部模板或静态资源变动后自动构建并重启。构建失败时保留旧服务，按 Ctrl+C 停止并清理临时文件。见[开发示例](docs/EXAMPLES.md)。
- 命名视图、布局和组件支持 `if`、`range` 与可选的 `else`。通过 `{{.}}` 读取列表当前项，支持按字段传给组件。新增 E067 至 E069 检查控制块、列表作用域和字段用途冲突。
- [文章预览](docs/EXAMPLES.md) 可通过 `POST /preview` 验证标签显示、空列表和转义。静态与动态渲染共用布尔类型检查和列表工作量上限。
- 新增 `layout`、`component` 和 `view 名称 layout 布局名`。支持模板嵌套和字段映射，按完整页面的上下文转义。新增 E060 至 E066 诊断引用、正文插槽、字段映射、循环和展开上限。
- [多页示例](examples/site.gr) 在首页、文章列表、详情页和文章 404 页共享导航和页脚，列表使用同一个组件渲染两张卡片。
- 支持 `view greeting => file "views/greeting.html"`，按入口文件所在目录加载 UTF-8 模板。路由传值、转义和静态预渲染与字符串视图一致。原有语法继续可用。
- 新增 E055 至 E059 检查路径、文件、编码、16 MiB 总量和静态目录重叠。外部模板中的 E046 同时显示 HTML 位置和声明来源。
- [站点](examples/site.gr) 直接引用 [greeting.html](examples/views/greeting.html)。打包测试从解压目录外构建，删除解压副本中的模板和样式表后验证独立部署。

## [v0.3.0](https://github.com/goralang/Gora/tree/v0.3.0) · 2026-12-20

- 新增文件级命名视图。路由通过 `ret 200 view greeting, { name: req.name }` 复用页面，保留内联 HTML、JSON、`view()` 函数和同名变量的写法。
- 编译器检查未使用的声明和未选中的分支。E053 表示视图未定义，E054 表示命令行程序缺少视图所需的服务入口。字段不匹配沿用 E047。
- 静态页面在编译时生成。动态路由共用同一声明的模板，独立渲染每个请求。转义与资源预算沿用 v0.2.0 的规则。
- [站点示例](examples/site.gr) 的首页和问候页共用标题与样式表。解压测试从包内构建站点，移到独立目录运行并验证两页和 CSS。

## [v0.2.0](https://github.com/goralang/Gora/tree/v0.2.0) · 2026-12-20

- 新增可选的 `cors "http://localhost:5173"` 声明。支持多个明确来源、按路由检查 OPTIONS 预检和 JSON POST。默认关闭，E051、E052 分别提示无效和重复的来源。
- 新增 `static "/assets" => "assets"`。资源随程序构建，支持 GET、HEAD、范围请求和按扩展名设置 MIME 类型。新增 E048 至 E050 诊断目录、文件类型和容量问题。
- 新增路由响应 `ret 200 html "<h1>{{.name}}</h1>", { name: req.name }`，支持固定 HTML 和按上下文转义的字段插值。见[站点示例](examples/site.gr)。
- 新增 E046、E047，检查占位符、HTML 上下文和字段对应关系。保留已有 JSON 返回语法及名为 `html` 的变量和函数。
- 在决定是否静态求值前检查所有路由，避免后续路由中的打印或文件操作影响前面页面的生成。

## [v0.1.1](https://github.com/goralang/Gora/tree/v0.1.1) · 2026-12-20

- 增加 JSON 请求回归测试，覆盖字段缺失、类型错误、非法输入、1 MiB 边界及失败后恢复。沿用 v0.1.0 的状态码。
- 新增 `scripts/package.py --native` 和 `--verify`。CI 在 Linux、macOS、Windows 测试本机开发包，发布流程在创建草稿前复核下载的正式包。
- 分开发行包与源码入门步骤，补齐[八个示例的验证方法](docs/EXAMPLES.md)，将后续设计与当前规范分开。

## [v0.1.0](https://github.com/goralang/Gora/tree/v0.1.0) · 2026-12-20

Gora 的首个单文件编译器原型。gorac 使用 Go 编写，将 `.gr` 源码转译为只依赖 Go 标准库的可执行程序。

### 语言与运行时

- 支持 `let`、`let~`、作用域检查、整数运算、字符串拼接、条件分支、函数和递归。
- 支持命名类型、`none`、`ok` / `err` 结果与 `?` 穷尽匹配。
- 支持一维数组、Unicode 码点索引和切片、字符串处理及 `loop` 遍历。
- HTTP 服务支持 GET、POST、路径参数、JSON 请求响应和请求内并发。通道等待支持取消和超时。
- 命令行程序支持 `main()`、参数、打印、退出码和 UTF-8 文本文件读写。

### 工具与发布

- 提供 `check`、`emit`、`build`、`run` 和中英文诊断 E001 至 E045。
- 新增 `fmt`、`fmt --check`、`fmt -w` 和 `version`。格式化保留注释与字面量，默认写入标准输出。
- 增加 Linux、macOS 和 Windows 的 amd64、arm64 打包脚本、SHA-256 校验和及标签触发的 Release 草稿流程。
- 收录设计草案、修订规范、8 个示例和 goralang 社区 DCO 贡献指南。

### 迁移提示与限制

- 早期原型中与关键字或保留内置名冲突的标识符需改名。比较负数请写 `a < -1`，避免与通道符号 `<-` 混淆。
- `build` 和 `run` 需要 Go 1.22+。当前仅支持单文件程序，数组只读且限一维。并发任务限定在请求内。
- JSON 请求体上限为 1 MiB。文件读写限 16 MiB 的 UTF-8 文本，HTTP 程序只接受固定文件路径。
- 详见[语言规范](docs/spec/01-language.md)和[编译器命令](docs/spec/02-compiler.md)。
