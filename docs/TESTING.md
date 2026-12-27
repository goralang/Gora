# 验收工具链

编辑器改动可先运行 `python3 scripts/check_lsp.py dist/sdk/gorac`（Windows 使用 `gorac.exe`）。服务在空工具路径下通过真实标准输入输出接收请求，核对连续增量修改、过期版本、错误帧、UTF-16 位置、未保存的跨模块修改、补全、跳转、格式化、错误恢复和关闭流程。独立包回归也会运行这组测试，并编译首页和 [API 手册](spec/03-api.md)中的完整示例。

单独从源码构建不需要 Python。下列外部回归与打包脚本在仓库根目录使用 Git、Python 3.10+、[本机链接环境](guides/llvm.md#选择平台)。完整回归会在本机使用临时 TCP 端口。Linux 需 `readelf`，macOS 需 `otool`，Windows 需 `dumpbin`。

## 选择检查

| 改动 | 命令 |
| --- | --- |
| 文档、版本与发布规则 | `python3 scripts/check_repo.py` 和 `python3 scripts/test_release.py -v` |
| 编译器或运行时 | `sh toolchain/build.sh`（Windows 用 `.\toolchain\build.ps1`），再运行 `python3 scripts/check_compat.py dist/sdk/gorac` |
| 测试发现、执行与诊断协议 | `python3 scripts/check_reports.py dist/sdk/gorac`，另见[2.5 成本与升级复测](benchmarks/tests-2.5.md#复测) |
| 工作区增量编译 | `python3 scripts/check_batch.py dist/sdk/gorac`，另见[批量性能复测](benchmarks/workspace.md#复测) |
| 多根符号搜索与取消 | `python3 scripts/check_lsp_search.py dist/sdk/gorac`，见[磁盘搜索](benchmarks/editor.md#未打开文件与取消) |
| 深层依赖与增量构建 | `python3 scripts/check_deep_workspace.py dist/sdk/gorac --rounds 3`，见[失效范围](benchmarks/workspace.md#深层依赖变更) |
| 编辑器长会话 | `python3 scripts/check_lsp_session.py dist/sdk/gorac`，见[双工作区复测](benchmarks/editor.md) |
| 数组诊断与编辑器 | `python3 scripts/check_type_warnings.py dist/sdk/gorac` 和 `python3 scripts/check_lsp_arrays.py dist/sdk/gorac`，见[第四阶段](PLAN-2.4.md#第四阶段的诊断与编辑器) |
| 一维数组标注 | `python3 scripts/check_arrays.py dist/sdk/gorac`。Linux 上另可运行 `python3 scripts/bench_arrays.py dist/sdk/gorac > dist/arrays.json`，见[调用成本](benchmarks/arrays.md) |
| 稳定排序与入库排名 | `python3 scripts/check_sort.py dist/sdk/gorac` 和 `python3 scripts/check_ranking.py dist/sdk/gorac`，见[测量与升级](benchmarks/ranking-2.10.md#复测) |
| 逐层扩大选区 | `python3 scripts/check_lsp_selection.py dist/sdk/gorac` |
| 字典与入库汇总 | `python3 scripts/check_dicts.py dist/sdk/gorac`、`python3 scripts/check_receiving.py dist/sdk/gorac`，见[同机对照](benchmarks/receiving-2.9.md#复测) |
| 构造字段提示 | `python3 scripts/check_lsp_inlay.py dist/sdk/gorac` |
| 带下标的循环与可选字段 | `python3 scripts/check_indexed.py dist/sdk/gorac` 和 `python3 scripts/check_inventory.py dist/sdk/gorac`，见[同机测量](benchmarks/inventory-2.8.md#复测) |
| 局部变量 | `python3 scripts/check_lsp_locals.py dist/sdk/gorac`，核对作用域、读写位置和改名编辑范围 |
| 记录数组与按行采样 | `python3 scripts/check_records.py dist/sdk/gorac` 和 `python3 scripts/check_readings.py dist/sdk/gorac`。另见[读取成本和升级复测](benchmarks/records-2.7.md#复测) |
| 记录字段补全与导航 | `python3 scripts/check_lsp_members.py dist/sdk/gorac`，使用标准输入输出发送协议请求 |
| 四列采样与 JSON 读取 | `python3 scripts/check_telemetry.py dist/sdk/gorac` 和 `python3 scripts/check_strict_json.py dist/sdk/gorac`。另见[2.6 批量读取与升级复测](benchmarks/arrays-2.6.md#复测) |
| 调用参数提示 | `python3 scripts/check_lsp_signatures.py dist/sdk/gorac`，使用标准输入输出发送协议请求 |
| 批量评分 | `python3 scripts/check_scores.py dist/sdk/gorac`。用 2.3.0 正式 SDK [复测原始行为](PLAN-2.4.md#复测第一阶段)时加 `--baseline-2.3` |
| 严格请求与共享校验 | `python3 scripts/check_strict_json.py dist/sdk/gorac` 和 `python3 scripts/check_scores.py dist/sdk/gorac --strict`，见[第三阶段](PLAN-2.4.md#第三阶段的严格请求读取) |
| 2.4 应用和性能 | `python3 scripts/test_bench_24.py` 离线核对两组存档，`python3 scripts/report_24.py docs/benchmarks/phase5-2.4/local` 汇总本机构建结果。Linux [复测步骤](benchmarks/phase5-2.4.md#复测) |
| Linux 批量评分性能 | `python3 scripts/bench_scores.py dist/sdk/gorac > dist/scores.json`，见[分档结果与环境](benchmarks/scores.md) |
| 编译、服务与交付 | `python3 scripts/standalone.py` |
| Linux 服务负载 | 构建后执行 `python3 scripts/test_bench_http.py -v` 与 `python3 scripts/bench_http.py > dist/http.json`，见[方法与对照数据](benchmarks/http.md#复现) |
| Linux 连接等待、任务调度与客户端开销 | 构建后执行 `python3 scripts/profile_http.py > dist/profile.json`，见[双版本复现方法](benchmarks/wakeup.md#复现方法) |
| 持续负载、突发与慢客户端 | Linux 构建后执行 `python3 scripts/bench_overload.py --connections 12 --deadlines`，见[多档对照](benchmarks/overload.md) |
| HTTP 统计与开销 | Linux 构建后执行 `python3 scripts/bench_stats.py --deadlines`，见[数据与复现](benchmarks/stats.md) |
| HTTP 持续运行 | Linux 构建后执行 `python3 scripts/bench_soak.py --csv dist/cycles.csv > dist/soak.json`，见[逐轮统计与资源趋势](benchmarks/soak.md) |
| 安装包 | 准备[平台打包工具](RELEASING.md#2-按需验收候选包)，执行 `python3 scripts/standalone.py --installers` |
| 固定候选 | 干净提交执行 `python3 scripts/standalone.py --rc 1`。分支上启动 [Release 工作流](RELEASING.md#2-按需验收候选包) |

PR 运行文档、清单、版本规则及 DCO 检查。涉及实现、[语言介绍](LANGUAGE.md)或[语法教程](SYNTAX.md)时增加 Linux 原生回归。六平台验收由手动候选或正式标签触发。维护运行时源码后按[生成说明](design/llvm.md#更新运行时)刷新 IR。

## 归档验证

输出在 `dist/standalone/packages` 和 `dist/standalone/evidence`。工作区中已有的历史包不作为输入。归档按清单读取，拒绝额外文件、重复成员、非法路径、摘要差异和错误架构。工作流汇总时复核每份 IR、宿主二进制与归档的对应关系。每个平台保留 `manifest.json`、`recovery/`、`dependencies.txt` 和 `result.json`。

启用安装包时，Linux 构建 DEB 和 RPM，macOS 构建 PKG，Windows 构建 EXE。测试使用临时目录，Windows 运行安装器的验证模式，其他系统解包后检查链接。逐文件比对 SDK，验证版本与模块输出。

Release 工作流还在一次性托管主机运行 `scripts/check_install.py`。Linux 在独立包数据库和根目录验证 DEB、RPM 命令链接的安装与移除。macOS 实装 PKG，经 `path_helper` 找到命令后执行卸载。Windows 验证静默安装、重装、卸载、预设和后加条目、空值、变量展开与注册表类型。交互式桌面提示不在自动检查范围内。

## v2 验收

- **自举**　[同一批引导材料](design/bootstrap.md)在两个新目录分别生成三代编译器。注入损坏后必须拒绝恢复，原编译器保持可用。两轮同平台二进制和复编 IR 一致。
- **安装**　从解压目录外调用工具链，覆盖中文与空格路径、参数引用、退出码、缺少 Clang、拒绝旧选项、硬链接与输出保护。
- **标准库**　[真实管道测试](../scripts/testdata/llvm/streams.gr)覆盖跨缓冲区 CRLF、短读、无效 UTF-8、JSON 数值和深度、目录排序及 URI 编解码。
- **项目**　运行 [Gora 自测](../examples/project/manager_test.gr)和[端到端回归](../scripts/check_projects.py)。在本机临时 Git 仓库创建标签和提交，覆盖版本选择、标签改指、多版本与传递依赖、离线重建、缓存和 vendor 独立校验、锁文件漂移、测试超时以及 LSP 依赖定位。交叉导入两个本地库，核对 LCOV 逐行记录、合并后 4/5 和筛选后 2/4 的结果。可独立执行 `python3 scripts/check_projects.py dist/sdk/gorac`。
- **测试和检查报告**　[黑盒回归](../scripts/check_reports.py)验证 13 次发现、13 次执行、9 次检查、11 次工作区命令、12 次用法错误。覆盖无运行库发现、同名选择、伪造输出、超时和主动退出 124、LCOV、错误文件隔离、缓存及成员顺序。既有错误与警告样例另核对诊断 JSON 和人类可读消息。

- **工作区**　[跨项目回归](../scripts/check_workspace.py)随项目测试执行，核对成员隔离、同来源的不同相对路径、标签改指、兼容与冲突锁定、跨项目未导入模块及分支门槛。固定预期包含同一行的三个判断、循环和错误传播。
- **依赖求解**　[成员与 Git 回归](../scripts/check_solver.py)使用临时仓库，将测试 HTTPS 地址映射到本机。验证成员间连续引用、未保存的库修改、覆盖率合并、跨项目统一提交、菱形传递依赖回溯、循环拒绝、标签改指和失败时的锁文件保护。
- **并行与增量**　[四成员对照](../scripts/check_batch.py)比较串行禁用缓存、并行冷启动和重跑时的输出、用例数与 LCOV。检查同时间戳改动、本地库传播、外部测试输入、损坏缓存、静态资源新增、无效锁和多成员失败。六平台按工作量和正确性验收，不设置墙钟阈值。
- **工作区搜索**　[协议回归](../scripts/check_lsp_search.py)覆盖未打开的文件、同名库、根目录增删、快照优先、取消、分帧和后续响应。[深层依赖回归](../scripts/check_deep_workspace.py)核对无变化、叶节点与中间节点修改后的命中数、实际替换的程序及全量构建结果。SDK 每平台执行 64 个辅助源码文件和 12 个检查或构建步骤，汇总时复核计数。
- **增量求解**　32 个成员共享临时 Git 库，核对下载次数、跨成员修复、离线恢复、篡改拒绝、远端标签更新及延迟回溯。CI 校验实际工作量，耗时另用[依赖求解基准](benchmarks/solver.md)在同一台机器交替测量。
- **工具**　运行 39 个示例入口，核对 115 份源码的词法与语法树摘要、格式化及幂等性。`toolchain/fixtures.json` 固定参考输出，初始预期取自 1.8 的 LLVM 前端与服务，变更源码时逐项复核摘要，测试时不调用历史编译器。
- **教程**　直接提取语言介绍与语法教程中的源码，核对命令行输出和退出码、跨模块调用、空名单错误、HTTP 状态码和 JSON 响应。
- **语言**　核心程序、静态求值、98 组中英文首错、50 项资源边界、24 个运行时反例和额外的整数、容器、UTF-8 与文件失败输入。
- **配置工具**　[对照用例](../scripts/check_config.py)将 33 个表达式分别放入静态路由和原生命令行程序，按独立预期核对两边的结果。另测 15 个双语诊断、运行时布尔检查、右侧副作用、命名错误跨模块传播和配置文件的退出码。
- **浮点数**　[专项回归](../scripts/check_float.py)对照静态路由与 CLI 的 28 组表达式、10 组非法输入及 3 组算术错误，另测 HTTP 响应、同名记录和十进制往返。平台上传前与六平台汇总时都核对测试清单。
- **JSON 配置**　[专项测试](../scripts/check_settings.py)检查缺失与空值、Unicode 路径、权限错误、读写失败、文件和 JSON 的资源边界、敏感配置脱敏，以及服务经模块调用时的限制。每个平台和汇总步骤都核对 11 个编译错误与 11 个配置文件反例。
- **记录数组**　[专项回归](../scripts/check_records.py)核对 43 组静态与原生结果、47 组双语诊断、14 个运行时错误和 4 个请求。另查跨模块同名声明、间接返回、循环引用、修改快照后首次检查和静态响应的深度边界。
- **字典**　[专项回归](../scripts/check_dicts.py)对照 35 组静态与原生结果、21 组双语诊断、5 个运行时反例和 4 次并发任务响应。检查覆盖写入、空值、循环快照、嵌套容器及含零字节的键。另测第 64 和 65 层容器与第 1,000,001 次迭代的位置。
- **稳定排序**　[排序回归](../scripts/check_sort.py)比较 30 组静态求值与原生结果，检查 25 个双语错误位置、5 个运行时失败和 6 次请求。保留相等元素的下标顺序和浮点零的位模式，验证混合类型、快照、请求预算和失败后恢复。
- **入库排名**　[端到端回归](../scripts/check_ranking.py)为每组计算总量比它大的组数，以此独立核对名次。53 组输入覆盖并列截断、字段拼写、溢出、1,024 行和 1 MiB 限制。汇总和排名合计 22 个测试，覆盖 68 行、56 个分支方向。
- **扩大选区**　[选区检查](../scripts/check_lsp_selection.py)通过标准输入输出核对 36 个请求，覆盖 128 个光标、相同与乱序位置、未保存修改、深层嵌套、代理对与 CRLF、错误恢复和排序函数提示。
- **入库汇总**　[端到端回归](../scripts/check_receiving.py)逐字节核对 51 组 CLI 和 HTTP 输入输出，包括拼写、首次有效行、大小写、重复键、总量溢出、行数和 1 MiB 上限。库的 10 个测试覆盖 41 行、28 个分支方向。
- **构造字段提示**　[协议回归](../scripts/check_lsp_inlay.py)核对 40 次请求，包含导入、遮蔽、未保存的修改、嵌套调用、半开范围、无效 UTF-16 位置和单行 512 个提示。
- **循环和默认值**　[专项回归](../scripts/check_indexed.py)核对静态与原生的 43 个结果、26 个双语反例、两处循环的 IR 和 4 次通道响应。另用[库存预检](../scripts/check_inventory.py)验证命令行与 HTTP 返回的每一个下标和字段。库的 8 个测试覆盖 40 行和 26 个分支方向。
- **局部变量**　[协议回归](../scripts/check_lsp_locals.py)核对 299 个请求，覆盖同名遮蔽、选择引用范围、读写高亮和重命名冲突。
- **记录字段**　[协议回归](../scripts/check_lsp_members.py)核对 185 个请求。覆盖循环和下标、导入和转发、命名构造式、遮蔽、未保存的文件、字段名尚未输入时的补全及 JSON 读取签名。
- **按行采样**　[端到端回归](../scripts/check_readings.py)对照 47 组命令行和 HTTP 输入，检查原始字节、错误顺序、Unicode、整数精度、空数组和资源边界。库的 7 个测试覆盖 27 行和 28 个分支方向。
- **数组标注**　[专项回归](../scripts/check_arrays.py)对照 42 组静态路由与原生执行结果，核对 57 组双语首错、14 组运行时位置和 3 次 HTTP 请求。覆盖四种标量数组、字段与结果、跨模块、空数组、不可变别名、写入和追加后的快照、启动时的全局数组、通道、错误恢复、格式化与 W001。平台构建和汇总均检查四项计数。
- **可选类型检查**　[专项回归](../scripts/check_type_warnings.py)核对 45 组双语 W001 的调用点和约束位置，以及 48 组无警告对照。实际运行其中 44 个命令行冲突程序，逐个对照 R001 的失败位置。另检查所有示例开启该选项仍无警告，已有首错的完整输出不变。
- **数组语言服务**　[协议回归](../scripts/check_lsp_arrays.py)在中英文会话合计检查 44 次功能请求和 22 次诊断同步。核对带数组标注的跨模块签名、内建返回类型、UTF-16 位置、跳转与重复格式化。未保存的修改影响引用方，关闭后恢复磁盘版本。
- **参数提示**　[协议回归](../scripts/check_lsp_signatures.py)检查 48 次请求和 2 个非法位置，覆盖部分输入、嵌套调用、字符串与注释、可见性和未保存的跨文件修改。
- **运行时定位**　用[源码标记](../scripts/diagnostics.py)核对退出码、标准输出及完整错误行。另用优化构建检查跨模块返回、中文文件名、CRLF、制表符、非 BMP 字符和循环预算。删除源文件后再次运行。并发请求按行核对服务端日志及出现次数，检查客户端收到的状态和正文。
- **服务标准库**　[专项回归](../scripts/check_service_stdlib.py)对照 36 项静态与运行时结果，核对 15 项诊断。并发请求携带合成凭据，逐条校验日志字段、值与条数。验证请求间额度重置与任务共享，Linux 另测标准错误阻塞时队列满、服务响应与关闭。
- **批量评分**　[专项回归](../scripts/check_scores.py)向 CLI 和 HTTP 传入相同的 32 组原始字节，核对退出码、JSON、HTTP 状态、内容类型和服务端错误位置。另测命令行用法与文件不存在。原版 2.3 的推断和诊断限制只在显式复测时检查。
- **严格请求**　[专项回归](../scripts/check_strict_json.py)包含 46 组静态与原生对照、17 组双语诊断和 43 次 HTTP 请求。另测批量转换、请求预算与超限后的恢复。验证原始键、数字拼写、空值、解析顺序、缓存与写入快照、上传握手、分块正文和跨请求隔离。严格评分复用 32 组对照并增加 4 组边界输入。
- **采样示例**　[端到端回归](../scripts/check_telemetry.py)对照 40 组文件和请求输入，验证字段名、下标、精度、4,096 行和 1 MiB 边界。库的 7 个测试覆盖 41 行和 42 个分支方向。
- **服务**　删除构建副本后核对 16 个服务的 348 份响应，其中原有 9 个服务保留 34 份响应摘要，旧版和严格评分分别逐字节核对 32 和 36 份响应，按列和按行采样分别核对 40 和 47 份响应，库存预检查验 55 份响应，入库汇总核对 51 份响应，入库排名核对 53 份响应。六个平台都要在默认 12 个连接占满时连续完成 24 次单个名额的交接，检查满载时能否阻止提前放行，并在释放后正常响应。覆盖连接上限 1 和 32、非法配置、沉默连接、连续过载下的 GET、HEAD、POST 与恢复。另测分块传输、非法请求、CORS、HEAD、范围、模板转义、并发、取消和超时。`dev` 验证依赖、资源、语法错误、占用端口、端口切换与关闭。
- **关闭与重启**　[进程回归](../scripts/check_shutdown.py)在六平台用 `100 Continue` 确认两条上传已接入。停止时拒绝排队请求，原请求仍可完成通道通信和响应。另测重复通知、450 ms 关闭超时、空闲退出、`run` 转发、同端口重新绑定和健康响应。POSIX 使用信号，Windows 使用继承事件和驱动输入管道。[开发模式](../scripts/check_standalone.py)验证同端口重载、超时后接管、换端口和最终退出时的在途请求。
- **HTTP 统计**　[进程回归](../scripts/check_http_stats.py)验证默认关闭、非法配置、全量字段、接入与清理平衡、并发、真实超时与业务状态码、过载、进程重启和关闭结果。用合成标记检查敏感信息，Linux 另测日志管道写满。性能对照与大文件写入超时按需运行。
- **负载与回收**　Linux 复用 HTTP 测试进程，以 1、8、16 路客户端运行两轮短回归。须能读取子进程的 `/proc` 内存、线程和文件描述符。校验排队响应、断开后的回收和每轮健康检查。原有基准脚本默认显式设置 8 以便历史对照，`bench_http.py --connections 12` 测试新默认值。完整基准按需运行，吞吐量和延迟分位数只用于同环境对照。

构建和恢复使用本地输入及独立临时目录，排除 PATH 中的既有编译器。托管主机可能预装其他工具。检出、环境准备、上传和下载使用网络，回环测试需要本机套接字权限。
