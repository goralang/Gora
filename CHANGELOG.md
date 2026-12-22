# 变更记录

## 未发布

- `gorac work check`、`build` 和 `test` 默认按成员[并行执行并复用增量产物](docs/guides/projects.md#并行执行与增量编译)，增加 `--jobs`、`--no-cache` 和 `--stats`。测试仍逐例执行，按文件合并覆盖率。见[性能对照](docs/benchmarks/workspace.md)。

- `resolve --remote` 支持[增量求解与缓存复用](docs/guides/projects.md#增量求解与缓存复用)，保留标签刷新，减少无关回溯。新增 `--refresh` 强制重新获取和 `--stats` 统计求解工作量。见[性能对照](docs/benchmarks/solver.md)。

- `gorac work link` 和 `unlink` 管理[本地成员引用](docs/guides/projects.md#引用本地成员)。编译器、语言服务和测试共享引用关系，工作区覆盖率合并同一库的命中。
- `gorac resolve --remote` 可[从 Git 稳定标签求解](docs/guides/projects.md#从远端求解版本)，跨项目回溯传递依赖冲突。默认 `resolve` 保持离线。

- 新增[多项目工作区](docs/guides/projects.md#多项目工作区)，支持按成员或批量运行检查和测试。`verify --strict` 检测同一来源的多提交，`resolve --dry-run` 预览离线版本对齐。
- `gorac test` 增加分支覆盖率与 `--branch-min`，`--cover-all` 计入未导入的项目库。工作区测试按成员路径合并 LCOV。

- `gorac test` 增加[行覆盖率、LCOV 报告、最低覆盖率和用例超时](docs/guides/projects.md#统计行覆盖率和限制耗时)，默认运行方式不变。
- 新增 [`deps`、`verify` 和 `outdated`](docs/guides/projects.md#查看依赖和升级风险)，支持查看传递依赖和多版本来源、独立校验离线副本、识别更新与标签变动。

- [Gora 项目工具](docs/guides/projects.md)支持创建项目、按稳定标签或提交引入 Git 库、更新、锁定与离线恢复。`pkg/` 导入由编译器和语言服务共享解析，日常检查和编译不访问网络。
- `gorac test` 自动发现测试函数，按名称筛选，每例独立进程执行。新增 `std/test` 断言、`data.sha256` 和 E091 至 E093 诊断。

- 用 Gora 重写[语言服务](docs/guides/lsp.md)，支持 UTF-16 增量同步。未保存源码保留在内存中，检查和格式化直接复用编译器。
- [标准库](docs/spec/03-api.md)增加按行和按字节读取标准输入、JSON 解码、目录读取与本地文件 URI 转换。
- [离线重建](docs/guides/llvm.md#自举编译器)使用 Clang 和 `stage0 bootstrap`。SDK 不再随附 Python 脚本。旧版 `GORA_PYTHON` 设置可以移除，请完整替换 SDK。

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
