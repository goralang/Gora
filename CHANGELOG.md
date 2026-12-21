# 变更记录

## 未发布

- 新编译的 HTTP 服务可用 [`GORA_HTTP_STATS=1`](docs/guides/http.md#http-服务统计) 向标准错误输出进程级 JSON 快照。默认关闭，覆盖活动连接、拒绝、超时和关闭结果。见[统计验证与性能对照](docs/benchmarks/stats.md)。
- 新编译的 HTTP 服务支持[优雅关闭与重启](docs/guides/http.md#优雅关闭与重启)。停止接入后默认等待 5 秒，可用 `GORA_HTTP_SHUTDOWN_MS` 调整。`gorac run` 转发停服通知，`gorac dev` 在更新时等待旧请求完成。
- 新编译的 HTTP 服务默认允许 12 个活动连接，支持 [`GORA_HTTP_CONNECTIONS`](docs/guides/http.md#连接上限和过载响应)。持续满载时尝试返回带重试提示的 503，分段收发共享读写期限。见[性能对照](docs/benchmarks/overload.md)。
- 调整 HTTP 监听器满载时的等待方式，修复请求内通道可能错过通知的问题。参见 8 个连接下的[并发性能对照](docs/benchmarks/wakeup.md)。
- 新增 [HTTP 服务负载基线](docs/benchmarks/http.md)，在 Linux 回归中检查连接占满、客户端断开后的请求处理和资源回收。
- 增加布尔短路运算、`std/num` 十进制整数转换和 `result` 函数内的 `let value = expr?` 错误传播。参见[端口配置示例](docs/guides/cli.md#检查端口配置)。
- 新增 [`gorac check --warn-types`](docs/spec/02-compiler.md#可选类型警告)，可选报告跨函数与跨模块的类型冲突，定位调用与约束来源。默认检查和退出码保持不变。
- 新编译的程序会在标准错误报告[运行时错误类别和源码行列](docs/spec/02-compiler.md#运行时诊断)，区分类型、下标、算术和资源限制。HTTP 详细诊断只写入服务端日志。
- 新增[语言介绍](docs/LANGUAGE.md)和[语法教程](docs/SYNTAX.md)，用同一份名单处理模块演示命令行与 HTTP 两个入口。
- 补充[能力评估](docs/MATURITY.md)，按验收条件整理[路线图](ROADMAP.md)，明确[版本选择](docs/VERSIONING.md)并归档已完成的 2.0 切换记录。
- 增加两种架构的 EXE、DEB、RPM、PKG 构建和校验，保留原有独立归档。

## [v2.0.0](https://github.com/goralang/Gora/releases/tag/v2.0.0) · 2026-12-21

- 编译器、格式化器与命令行统一使用 Gora 源码。LLVM 是唯一后端。`emit` 输出宿主 LLVM IR，`build`、`run` 和 `dev` 调用 Clang。
- 删除 Go 版编译器、Go 和 C++17 生成器、专属模板及工具链依赖。移除 `--backend` 及旧目标选择。请按[迁移清单](docs/MIGRATING.md)更新构建、调试输出和恢复脚本。
- `dev` 在回环地址运行。编辑源码、依赖、模板或静态文件时自动检查变化，编译失败期间保留旧服务。
- [六平台独立包](docs/guides/llvm.md)附带同版编译器源码、运行时、离线文档和恢复材料。[正式构建](https://github.com/goralang/Gora/actions/runs/50772330178)通过两轮三代自举、解压与故障回退。
- 所有早期版本已停止维护。新版公开下载核验通过后，旧版 GitHub Release 及附件已移除，全部 Git 标签与源码历史保留。

## 历史记录

查阅[切换前的完整记录](https://github.com/goralang/Gora/blob/3ebf8e8a2cfc9fbe8cf241a5cc33b4ac31eec3c6/CHANGELOG.md)及[历史标签](https://github.com/goralang/Gora/tags)。
