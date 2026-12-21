# 按改动选择验证

本页命令适用于 1.x 过渡期。新增 LLVM 功能先补独立预期，再做旧后端对照。切换后的必测范围见 [v2 验收](#v2-验收)。

在仓库根目录执行。文档检查需要 Python 3.9+，编译器测试另需 Go 1.22+。竞态检测需要支持 `-race` 的平台和 C 工具链。集成测试需要能监听本机临时端口。

| 改动 | 先运行 | 关注点 |
| --- | --- | --- |
| 文档与发布规则 | `python3 scripts/check_repo.py` 和 `python3 scripts/test_release.py` | 本地 Markdown 文件与章节链接、打包输入、版本与任务选择 |
| 词法、语法或格式化 | `go test ./internal/parser ./internal/formatter ./cmd/gorac` | 入口与库、首个差异、UTF-8 位置、二次格式化结果 |
| [Gora IR](design/ir.md) | `go test ./internal/ir ./internal/lower ./internal/native ./cmd/gorac` | 校验反例、求值顺序、变量遮蔽、JSON 往返、后端重放与诊断一致性 |
| 模块与类型 | `go test ./internal/modules ./internal/sema ./cmd/gorac` | 跨模块转发、两种记录构造、字符串错误兼容 |
| 求值、容器或文件 | `go test ./internal/... ./cmd/gorac` | 对照编译期和运行时，验证写入失败后原文件不变 |
| [LLVM 后端](guides/llvm.md) | `python3 scripts/check_llvm.py ./bin/gorac` | 使用 Clang、Go 和 C++17 对照整数程序，检查值与容器、五个示例、退出码和诊断。Linux 可加 `--sanitize` 检查内存 |
| LLVM 编译器自举 | `python3 scripts/llvm_bootstrap.py ./bin/gorac --extensive` | 三代 IR、复编、23 个示例、98 项双语诊断与 39 项边界测试，另验证同时嵌入 16 MiB 页面和 16 MiB 二进制资源的站点。追加 `--out dist/llvm-local` 保留产物 |
| 原生编译器自举 | `python3 scripts/native_bootstrap.py ./bin/gorac --extensive` | N2、N3 和复编结果，文件、JSON、模板、原生 HTTP、98 组双语反例与扩展边界 |
| [原生后端](guides/native.md) | `python3 scripts/check_native.py ./bin/gorac --full` | 隔离构建路径、双语诊断、资源边界、14 个命令行工具、前端对照与全部 8 个服务的 Go 响应对照 |
| [实验性编译器](guides/bootstrap.md) | `python3 scripts/bootstrap.py` | 连续重建、逐字节比较生成源码，核对诊断、CLI、文件和 JSON 路由 |
| 干净重建和回退 | `python3 scripts/rebuild.py --out dist/bootstrap` | 两轮空缓存自举、复编、故障注入和 Go 版恢复，见[演练步骤](guides/bootstrap.md#干净重建与回退) |
| 归档 | `python3 scripts/package.py --native` | 只构建和解压本机包，结束后清理 |
| 全量回归 | `python3 scripts/check.py` | 格式、vet、Go 测试、示例、兼容样例、前端和格式化对照 |
| 并发与服务 | `python3 scripts/check.py --race` | 同时检查编译器和生成的服务，无需先跑普通全量回归 |

前端差异请保留原始输入、模式、错误阶段、错误码、文件内偏移和行列。若能成功解析，请指出首个不同的词法单元或 AST 字段。格式化问题另附预期输出、标准错误和退出码。性能改动按[前端](design/frontend.md#开销与复测)或[格式化器](design/gorafmt.md#开销与复测)的相同样例复测。

## GitHub Actions

- 每个 PR 都核对 DCO、文档和版本规则。仅 Markdown、许可证、NOTICE 或 Issue 模板变化时，跳过 Go 矩阵。
- 其他改动在 Linux 测 Go 1.22 和稳定版，在 macOS、Windows 测稳定版。Linux 稳定版开启竞态检测并执行干净重建和回退演练。生成源码、日志、清单和差异文件在 Actions 的 `bootstrap-evidence` 中保留 7 天。变更脚本、工作流、示例、归档内的运行时源码或 VERSION 时，三个稳定版任务另测本机归档。
- Linux 稳定版执行 `python3 scripts/check.py --race --native-backend full`，macOS 执行 `python3 scripts/check.py --native-backend smoke`。这两项需要系统 C++17 编译器，`full` 另需 Clang。`package.py --native` 只表示本机归档，与后端选择无关。
- 新提交会取消同一 PR 的旧编译检查。分支推送和合并不会重复触发矩阵。直接推送需要复测时，在 [Go 工作流](https://github.com/goralang/Gora/actions/workflows/ci.yml) 选择分支并手动运行完整矩阵。
- 候选包和正式标签的验证见[发布手册](RELEASING.md)。

## 自举边界

[边界测试](https://github.com/goralang/Gora/blob/main/scripts/check_limits.py)对照 Go 版和 Gora 版。常规 28 项包含表达式和语句深度、64 层数组、128 层调用、类型环、32 层导入、128 个依赖、模板组合与外部文件首错。扩展模式另对照 Go 版与 Stage 3 的 11 项大输入，覆盖静态拼接、HTML 转义、8 MiB 依赖、16 MiB 页面和资源、4096 个静态文件。可独立运行 `python3 scripts/bootstrap.py --extensive`。

## 归档验证

Linux 和 macOS（`darwin`）使用 tar.gz，Windows 使用 zip，均覆盖 amd64 和 arm64。每个原生测试先校验归档摘要、版本、提交和平台，再执行以下检查。

| 范围 | 验收要点 |
| --- | --- |
| 核心兼容 | 多文件程序输出与退出码、UTF-8 字节边界、19 个中英文首错案例 |
| 示例与服务 | 核对示例清单、格式和语义，验证 `/ping`、布局、转义、静态资源、404 与文件复制 |
| 位置与工具 | 关闭模块下载并在包外构建，检查中文、表情、CRLF、EOF、还原原文和格式化幂等性 |
| 实验性编译器 | 在包外构建，清空 PATH 转译并运行 `words.gr`。加 `--bootstrap` 时还用包内编译器、源码和运行时重建三代，执行全部示例、每代 98 个双语诊断反例和常规边界用例 |
| LLVM 自举 | `--bootstrap` 时重建 L1 至 L3，要求 L2、L3 和复编逐字节一致。运行 15 个命令行示例，构建并运行 8 个服务，删除构建用的源码副本后比对两版 LLVM 生成器的响应状态、类型和正文，并用引导编译器与三套第三代编译器输出 LLVM IR，比较三套第三代的输出，调用 Clang 构建并核对程序输出、退出码、24 个运行时失败样例和服务双语 E011，另用每套编译器构建、执行五个示例和综合值测试 |
| 前端与索引 | 清空程序 PATH，对照 Go 版词法单元和 AST，验证失败无部分输出、旧索引不变 |

`--verify` 只执行当前宿主对应的包。复测候选包时使用 `python3 scripts/package.py --rc 1 --verify dist/<版本>`，保持检出提交和候选序号一致。追加 `--bootstrap` 可重做该平台的三代自举。候选与正式工作流会核对六个平台的 G2、N2 和去除运行时前缀的 LLVM 编译器主体摘要。原生第三代编译器复编自身并构建其余 22 个示例。启动站点前移除构建时的示例副本，确认服务独立运行。通过回环地址检查路由优先级、HEAD、分块上传、JSON 限制、错误后恢复、模板转义、CORS、静态文件范围、通道快照、等待超时、任务回收与并发请求。原生编译器从同一归档的 Gora 源码和 C++ 运行时重建，Windows 使用原生架构的 MSVC 开发环境。正式包复测见[发布手册](RELEASING.md)。

## v2 验收

以下是待实现的发布检查。使用[同一候选提交](RELEASING.md#v200-切换与清理)，在 Linux、macOS 和 Windows 各自的 amd64、arm64 主机执行。以固定输入与独立预期为准，不要求机器上存在旧编译器。

| 项目 | 通过条件 |
| --- | --- |
| 依赖与重建 | [三代 LLVM 自举、复编、故障注入和离线恢复](design/bootstrap.md#独立构建验收)全部通过，记录每代摘要、目标架构、链接输入与差异 |
| 语言与工具 | 覆盖现有 23 个入口及新增示例，核对静态求值、程序输出、退出码、文件内容、格式化幂等性与源码定位 |
| 诊断与资源 | 保留现有 98 组双语首错、28 项常规和 11 项扩展边界覆盖。验证长度、深度、溢出、内存回收、超时、工具缺失和失败后原文件不变 |
| HTTP 与站点 | 保留现有 8 个服务、32 个响应对照与异常请求测试。验证任务取消、通道快照、模板转义、独立资源、热重载和构建失败后继续服务 |
| 最终归档 | 核对平台与校验清单，在包外空目录按公开文档执行所有命令。旧后端参数应给出迁移提示，不能静默切换 |

涉及规范变化的用例要保留原始输入、迁移说明和新版预期。每个平台保存日志、归档清单与测试结果，区分已执行、失败和未覆盖项。
