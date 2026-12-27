# 变更记录

## v2.10.0（开发中）

- [稳定排序](docs/spec/03-api.md#稳定排序)支持整数、浮点数和字符串数组。`sort.asc` 和 `sort.desc` 返回排序后的副本，`sort.indices` 和 `sort.indices_desc` 返回原下标。两个方向都保持相等元素的顺序。
- [入库排名](docs/EXAMPLES.md#入库排名)按货号汇总后排名，保留截止名次上的所有并列项。命令行与 HTTP 共用规则，错误行仍按输入顺序报告。
- [扩大选区](docs/guides/lsp.md#逐层扩大选区)从光标所在的词或值扩展到表达式、语句和函数。语言服务支持多光标、未保存的修改和排序调用的参数提示。
- 编译器在检查语法时记录源码位置，省去生成 LLVM 和收集覆盖率所需的一次词元遍历。循环额度保持不变。
- 参见[升级与回退](docs/spec/04-compatibility.md#从-29-升级到-210)、[同机测量](docs/benchmarks/ranking-2.10.md)和[验收记录](docs/PLAN-2.10.md)。

## [v2.9.0](https://github.com/goralang/Gora/releases/tag/v2.9.0) · 2026-12-27

[六平台正式构建](https://github.com/goralang/Gora/actions/runs/52071118761) · [完整差异](https://github.com/goralang/Gora/compare/v2.8.0...v2.9.0)

- [字典遍历](docs/spec/01-language.md#遍历字典)用 `loop key, value in d` 同时取得键和值。保留首次插入顺序和循环开始时的快照，`len(d)` 返回键数。
- [`dict.get_or`](docs/spec/03-api.md#字典的缺键与空值)只为缺键选择默认值。默认值表达式每次都会求值，已有的 `none`、`false`、零和空字符串都会保留。
- [入库汇总](docs/EXAMPLES.md#入库汇总)提供 CLI 与 HTTP 示例，按首次有效入库顺序合并同一货号，并报告未知字段、负数量和总量溢出。
- [语言服务](docs/guides/lsp.md#构造字段提示)为按位置构造的记录显示字段名，识别字典键和序列下标。未标注的动态输入需要运行时确认键的类型。
- 修复静态求值在嵌套字典或数组写入时可能提前触发编译器内部深度限制的问题。通过无标注参数写入字典的匿名对象和未匹配结果也会被拒绝。
- 参见[升级与回退](docs/spec/04-compatibility.md#从-28-升级到-29)、[同机测量](docs/benchmarks/receiving-2.9.md)和[验收记录](docs/PLAN-2.9.md)。

## [v2.8.0](https://github.com/goralang/Gora/releases/tag/v2.8.0) · 2026-12-27

[六平台正式构建](https://github.com/goralang/Gora/actions/runs/52054930539) · [完整差异](https://github.com/goralang/Gora/compare/v2.7.0...v2.8.0)

- [带下标的循环](docs/spec/01-language.md#带下标的循环)同时绑定位置和元素。`continue` 后仍按输入编号，字符串按 Unicode 码点计数。
- [严格 JSON 读取](docs/spec/03-api.md#缺键时使用默认值)增加 `get_int_or`、`get_float_or`、`get_string_or` 和 `get_bool_or`。只对缺键使用默认值，已有值继续检查类型和精度。
- [库存预检](docs/EXAMPLES.md#库存预检)让命令行和 HTTP 共用一份报告，一次列出每行的问题并保留合格项。
- [编辑器](docs/guides/lsp.md#局部变量)支持局部变量的跳转、悬停、查找引用、读写高亮和重命名，识别嵌套遮蔽和未保存的修改。
- 旧项目可按[升级与回退说明](docs/spec/04-compatibility.md#从-27-升级到-28)复测。参见[同机测量](docs/benchmarks/inventory-2.8.md)和[开发验收记录](docs/PLAN-2.8.md)。

## [v2.7.0](https://github.com/goralang/Gora/releases/tag/v2.7.0) · 2026-12-26

[六平台正式构建](https://github.com/goralang/Gora/actions/runs/52005846811) · [完整差异](https://github.com/goralang/Gora/compare/v2.6.0...v2.7.0)

[按行采样](docs/EXAMPLES.md#按行采样)将每行数据保存在同一个记录中。命令行与 HTTP 共用一个库，遇到错误能定位到具体行和字段。SDK 自带可运行的 JSON 文件。旧项目可以继续使用按列读取，采用新接口前请看[升级与回退](docs/spec/04-compatibility.md#从-26-升级到-27)。

- [命名记录数组](docs/spec/01-language.md#命名记录数组)支持 `[Reading]` 和 `[rows.Reading]`，可用于函数参数、普通返回、记录字段和 `result` 成功值。跨模块保留类型身份。修复了部分静态响应包含记录或未匹配的结果值时触发编译器内部错误的问题。
- [`std/json`](docs/spec/03-api.md#严格-json) 增加 `get_int`、`get_float`、`get_string`、`get_bool`，直接按原有严格规则读取字段。见[读取成本与传参对照](docs/benchmarks/records-2.7.md)。
- 原生语言服务支持[记录字段补全、悬停与跳转](docs/guides/lsp.md#记录字段)。下标、循环、错误传播和跨模块未保存的修改都能保留可确定的字段信息。

## [v2.6.0](https://github.com/goralang/Gora/releases/tag/v2.6.0) · 2026-12-26

[六平台正式构建](https://github.com/goralang/Gora/actions/runs/51928589634) · [完整差异](https://github.com/goralang/Gora/compare/v2.5.0...v2.6.0)

[批量采样](docs/EXAMPLES.md#批量采样)示例用同一个库处理 JSON 文件和 HTTP 请求，校验四列数据，保留启用且达到温度阈值的记录。旧项目无需改写。使用新语法前请看[升级与回退](docs/spec/04-compatibility.md#从-25-升级到-26)。

- [一维数组标注](docs/spec/01-language.md#一维数组标注)支持 `[int]`、`[string]`、`[float]` 和 `[bool]`，可用于函数参数、普通返回、记录字段和 `result` 成功值。已知冲突在检查时定位，动态冲突报告首个错误下标。无标注接口保留原有行为。
- [`std/json`](docs/spec/03-api.md#严格-json) 增加 `as_ints`、`as_strings`、`as_floats` 和 `as_bools`。沿用单值读取规则，出错返回下标和原因，不改变原文档。见[逐项与批量读取对照](docs/benchmarks/arrays-2.6.md)。
- 原生语言服务增加[参数提示](docs/guides/lsp.md#参数提示)。输入调用时可以查看当前参数、记录构造顺序和返回类型。支持跨模块未保存的修改。

## [v2.5.0](https://github.com/goralang/Gora/releases/tag/v2.5.0) · 2026-12-26

[六平台正式构建](https://github.com/goralang/Gora/actions/runs/51882298655) · [完整差异](https://github.com/goralang/Gora/compare/v2.4.0...v2.5.0)

2.5 可以从[评分库测试](docs/EXAMPLES.md#单独运行评分测试)中精确选中 `test_score`，跳过同名前缀的两个用例。已有命令继续输出原来的文本。先用独立的 SDK 目录按[升级与回退说明](docs/spec/04-compatibility.md#从-24-升级到-25)复测原项目。

- `gorac test --list` 只解析语法，无需 Clang，也不会运行项目代码。`--exact NAME` 可重复，适合挑选同一文件中的多个测试。`--filter` 继续按子串匹配。
- `test --json` 和 `work test --json` 分开记录通过、失败、超时和文件错误。工作区结果按清单排序。启用覆盖率时，[版本 1 报告](docs/spec/02-compiler.md#结构化报告)包含逐行、逐分支的命中值，仍可同时输出 LCOV。
- `check --json` 和 `work check --json` 提供可本地化的首条诊断、UTF-8 字节偏移和 UTF-16 位置。W001 仍需 `--warn-types` 开启，单独的警告不改变成功退出状态。
- 前端减少一次对全部词法单元的扫描。现有源码、项目清单、锁文件和资源限制保持兼容。[本机对照](docs/benchmarks/tests-2.5.md)记录了发现、首次切换用例和复用编译产物的耗时。

## [v2.4.0](https://github.com/goralang/Gora/releases/tag/v2.4.0) · 2026-12-25

[六平台正式构建](https://github.com/goralang/Gora/actions/runs/51702759295) · [完整差异](https://github.com/goralang/Gora/compare/v2.3.0...v2.4.0)

2.4 让命令行工具和 HTTP 路由可以对同一份 JSON 使用相同的校验函数。例如，分数列表中第二项是字符串时，两端都能指出 `scores[1]`。从 2.3 升级时，先把 2.4 便携包解压到独立目录，按[升级与回退说明](docs/spec/04-compatibility.md#从-23-升级到-24)验证原项目。

数组标注和严格请求读取均须显式选用。给已有公开函数添加标注时，请先核对调用方。需要向客户端返回 400 的路由应先检查输入，直接把不可信数组传给带标注的参数可能触发运行时错误。W001 仍默认关闭。

- [可选类型警告](docs/spec/02-compiler.md#可选类型警告)能识别 `args()`、`split()` 的元素和直接遍历已知混合数组时的类型冲突。带标注的数组常量切片可定位到错误元素。[语言服务](docs/guides/lsp.md#验证和限制)在悬停和补全中显示规范化的数组签名。
- HTTP 路由可用 [`json.request(req)`](docs/guides/http.md#严格读取请求体) 严格解码请求。支持区分缺失字段与 `null`，拒绝重复键。[严格评分示例](docs/EXAMPLES.md#严格批量评分)与 CLI 共用校验函数。旧 `req.json` 保留原行为。
- 函数参数与普通返回值可选用 [`[int]` 和 `[string]`](docs/spec/01-language.md#一维数组标注)。已知冲突在编译时报告，动态元素冲突给出首个错误下标。未标注数组仍可混用不同类型。
- 新增[批量评分示例](docs/EXAMPLES.md#批量评分)。命令行工具和 HTTP 服务共用整数与范围检查，返回首个错误元素的下标。服务沿用 2.3 的请求字段读取，部分非法输入无法精确定位，仅供本地对照。
- [本机性能对照](docs/benchmarks/phase5-2.4.md)记录了严格读取和数组标注的成本、编译器自举、工作区、编辑器与 HTTP 资源回收。大批量整数请求使用严格读取后尾延迟降低，深层工作区全命中构建的峰值内存在[多轮复测](docs/PLAN-2.4.md#第六阶段的候选验收)中有波动。

## [v2.3.0](https://github.com/goralang/Gora/releases/tag/v2.3.0) · 2026-12-24

[六平台正式构建](https://github.com/goralang/Gora/actions/runs/51538388472) · [完整差异](https://github.com/goralang/Gora/compare/v2.2.1...v2.3.0)

2.3 允许库作者逐个标注函数类型，扩展命令行工具和 HTTP 服务的标准库，并支持在编辑器中搜索未打开的文件。现有 2.2 项目可先用原源码验证兼容性。建议把 2.3 SDK 解压到单独目录，按[升级与回退说明](docs/spec/04-compatibility.md#从-22-升级到-23)对照检查。

本轮保留整数除法、原有 JSON 数字表示及默认警告策略。工作区符号查找仍为实验功能，受搜索范围和资源上限限制。

- [工作区符号](docs/guides/lsp.md#工作区符号搜索)支持按需搜索未打开的本地源码、动态增删工作区文件夹和取消请求。打开文档时优先使用未保存的内容。
- 新增 [`std/time`、`std/math`、`std/random`](docs/spec/03-api.md#时间数学与随机数) 和 [`std/log`](docs/spec/03-api.md#结构化日志)。[采样服务](docs/guides/http.md#采样服务与日志脱敏)展示 UTC 时间、采样率限制和脱敏访问日志。
- 增加命令行 [`std/env`、`std/path` 与限量文件读写](docs/spec/03-api.md#环境变量与路径)，新增 [`std/json` 严格解码与字段读取](docs/spec/03-api.md#严格-json)。[配置工具](docs/guides/cli.md#读取-json-配置)支持 `--json`，原有文本配置和 `std/data` 行为保留。
- 新增有限 `float` 的四则运算、比较、类型标注和 [`std/num` 显式转换](docs/spec/03-api.md#浮点转换)。保留整数除法、大整数精度与 JSON 数字原文。
- 命令行工具可用 [`std/bytes` 和 `std/fs`](docs/spec/03-api.md#字节缓冲区)读写二进制数据，支持零字节与非法 UTF-8。文本接口继续校验编码。
- 新增[可选参数与返回类型](docs/spec/01-language.md#可选函数类型标注)。支持跨模块检查和动态校验。原生测试函数可标注 `: bool`，语言服务能定位带标注的参数。
- 循环支持 `break` 和 `continue`，可从嵌套分支与匹配块控制最内层循环。见[循环语义](docs/spec/01-language.md#数组循环和请求内并发)。

## [v2.2.1](https://github.com/goralang/Gora/releases/tag/v2.2.1) · 2026-12-23

[六平台安装与卸载验证](https://github.com/goralang/Gora/actions/runs/51231858970) · [完整差异](https://github.com/goralang/Gora/compare/v2.2.0...v2.2.1)

- Windows 安装程序自动维护当前用户的 PATH。重装避免重复，卸载保留原有条目和后续修改。macOS 安装包增加 `paths.d` 配置和按清单卸载的工具。Linux 沿用包管理器维护的 `/usr/bin/gorac`。详见[安装与卸载](docs/guides/llvm.md#系统安装包)。
- 增加 [VS Code 插件 v0.2.0 下载与使用说明](docs/guides/lsp.md#连接-vs-code)，涵盖原生服务自动接入、CLI 回退、项目测试和工作区命令。
- 保持 2.2.0 的语言和命令行接口。便携归档不更改环境变量。安装或卸载后请重开终端和编辑器。

## [v2.2.0](https://github.com/goralang/Gora/releases/tag/v2.2.0) · 2026-12-23

[六平台正式构建](https://github.com/goralang/Gora/actions/runs/51106577947) · [完整差异](https://github.com/goralang/Gora/compare/v2.1.1...v2.2.0)

这一版把创建项目、管理依赖、编辑、构建和测试串成一条完整路径。兼容 2.1 的单文件程序与相对导入。请阅读[升级与回退说明](docs/spec/04-compatibility.md#从-211-升级到-22)。

### 项目和依赖

- `gorac init` 创建项目。`add`、`remove`、`install` 和 `update` 管理 Git 依赖。`gora.lock` 固定提交和源码摘要，`vendor` 和本地缓存支持离线恢复。`deps`、`verify` 与 `outdated` 分别用于查看依赖图、校验源码和查询升级。
- `gorac work` 管理多个项目，`work link` 和 `work unlink` 控制本地成员引用。`verify --strict` 和 `resolve --dry-run` 可离线发现和预览版本冲突。
- `resolve --remote` 按稳定标签求解传递依赖并回溯冲突路径，复用经校验的锁定源码。支持 `--allow-source`、`--refresh` 和 `--stats`。见[依赖求解对照](docs/benchmarks/solver.md)。

### 测试与增量构建

- `gorac test` 支持自动发现、`std/test` 断言、按名称筛选和逐例超时。行与分支覆盖率可设门槛，`--cover-all` 计入未导入的库，`--coverprofile` 导出 LCOV。
- `work check`、`work build` 和 `work test` 默认并行，支持 `--jobs`、`--no-cache` 和 `--stats`。检查和编译产物可复用，测试用例始终重跑。共享资源的项目可用 `--jobs 1`。见[批量性能对照](docs/benchmarks/workspace.md)。

### 自举、标准库和编辑器

- [源码构建](README.md#从源码构建)、SDK [离线自举](docs/guides/llvm.md#自举编译器)和语言服务均无需 Python。Gora 驱动校验种子、复编三代并核对重放结果。维护脚本独立复核产物。
- [标准库](docs/spec/03-api.md)新增标准输入读取、JSON 解码、目录与 URI 处理、`data.sha256` 和断言。项目依赖和测试增加 E091 至 E093 诊断。
- [实验性语言服务](docs/guides/lsp.md)用 Gora 实现，支持 UTF-16 增量编辑、未保存的项目依赖和跨工作区的打开文档符号搜索。编辑时跳过未变的诊断，合并共享库重复错误。旧配置中的 `GORA_PYTHON` 可以移除。

## [v2.1.1](https://github.com/goralang/Gora/releases/tag/v2.1.1) · 2026-12-22

[六平台正式构建](https://github.com/goralang/Gora/actions/runs/50859367096)和[完整差异](https://github.com/goralang/Gora/compare/v2.1.0...v2.1.1)。

- 编辑器可用 [`gorac lsp`](docs/guides/lsp.md) 检查未保存的代码，获取补全、悬停、定义、函数引用、私有函数重命名、符号和格式化。实验性服务通过标准输入输出连接，需要 Python 3.10+，默认关闭。
- 修订[文档入口](docs/README.md)、平台排错、语法与命令行参考。补充[完整 API 表](docs/spec/03-api.md)和 HTTP 部署说明，离线 SDK 收录参考手册与编辑器配置。
- 2.1.0 的应用源码与常规构建命令无需修改。请完整替换 SDK，避免混用编译器、运行时和协议适配器。回退时关闭客户端的 serverPath 并切回原 SDK。

## [v2.1.0](https://github.com/goralang/Gora/releases/tag/v2.1.0) · 2026-12-22

本轮集中改进输入校验、错误定位和 HTTP 服务运维。保留原有语法与默认检查方式。[六平台正式构建](https://github.com/goralang/Gora/actions/runs/50840615937)通过自举、离线恢复和回归，提供 6 个便携归档与 8 个安装包。

**升级提示**　请保留原 SDK 和应用程序。下面的运行时变化在重新编译后生效。HTTP 服务默认活动连接上限由 8 调整为 12，资源受限时可设置 `GORA_HTTP_CONNECTIONS=8`。依赖旧错误文本的脚本请改为识别错误码。详见[升级与回退](docs/spec/04-compatibility.md#从-20-升级)。

### 语言与诊断

- 支持布尔短路运算与取反、`std/num` 十进制整数转换和 `result` 函数内的 `let value = expr?` 错误传播。参见[端口配置示例](docs/guides/cli.md#检查端口配置)。
- 新增 [`gorac check --warn-types`](docs/spec/02-compiler.md#可选类型警告)，可选报告跨函数与跨模块的类型冲突，定位调用与约束来源。默认检查和退出码保持不变。
- [运行时诊断](docs/spec/02-compiler.md#运行时诊断)区分类型错误、下标越界、算术错误和资源超限。提供源码文件与行列，HTTP 详细诊断仅写入服务端日志。

### HTTP 服务

- 满载时按空位唤醒监听器，修复请求内通道可能错过通知的问题。持续满载时尝试返回带重试提示的 503，分段收发共享读写期限。参见[连接上限和过载响应](docs/guides/http.md#连接上限和过载响应)。
- 支持[优雅关闭与重启](docs/guides/http.md#优雅关闭与重启)。默认等待在途请求 5 秒，可用 `GORA_HTTP_SHUTDOWN_MS` 调整。`gorac run` 转发停服通知，`gorac dev` 在更新时等待旧请求完成。
- 设置 [`GORA_HTTP_STATS=1`](docs/guides/http.md#http-服务统计) 可向标准错误输出进程级 JSON 快照，默认关闭。覆盖活动连接、拒绝、超时和关闭结果。见[统计开销](docs/benchmarks/stats.md)和[持续运行验证](docs/benchmarks/soak.md)。

### 安装与学习

- 六个平台保留便携归档，新增 amd64、arm64 两种架构的 [EXE、DEB、RPM 和 PKG](docs/guides/llvm.md#系统安装包)。安装包不含 Clang 或平台 SDK，未做系统代码签名或 macOS 公证。
- 新增[语言介绍](docs/LANGUAGE.md)和[语法教程](docs/SYNTAX.md)，用同一份名单处理模块演示命令行与 HTTP 两个入口。补充[能力评估](docs/MATURITY.md)、[路线图](ROADMAP.md)和[版本规则](docs/VERSIONING.md)。

## [v2.0.0](https://github.com/goralang/Gora/releases/tag/v2.0.0) · 2026-12-21

- 编译器、格式化器与命令行统一使用 Gora 源码。LLVM 是唯一后端。`emit` 输出宿主 LLVM IR，`build`、`run` 和 `dev` 调用 Clang。
- 删除 Go 版编译器、Go 和 C++17 生成器、专属模板及工具链依赖。移除 `--backend` 及旧目标选择。请按[迁移清单](docs/MIGRATING.md)更新构建、调试输出和恢复脚本。
- `dev` 在回环地址运行。编辑源码、依赖、模板或静态文件时自动检查变化，编译失败期间保留旧服务。
- [六平台独立包](docs/guides/llvm.md)附带同版编译器源码、运行时、离线文档和恢复材料。[正式构建](https://github.com/goralang/Gora/actions/runs/50772330178)通过两轮三代自举、解压与故障回退。
- 所有早期版本已停止维护。新版公开下载核验通过后，旧版 GitHub Release 及附件已移除，全部 Git 标签与源码历史保留。

## 历史记录

查阅[切换前的完整记录](https://github.com/goralang/Gora/blob/3ebf8e8a2cfc9fbe8cf241a5cc33b4ac31eec3c6/CHANGELOG.md)及[历史标签](https://github.com/goralang/Gora/tags)。
