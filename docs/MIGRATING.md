# 迁移到 v2.0.0

v2.0.0 尚未发布。下表用于提前检查项目中的工具链依赖。今天可运行的命令见[编译器手册](spec/02-compiler.md#命令行)，LLVM 当前覆盖范围见[试用指南](guides/llvm.md)。

## v1.9.0 独立包迁移清单

本轮冻结下列迁移范围。源码中的 `cmd/gorac` 和旧版 `examples/gorac.gr` 保留作 1.x 对照。独立包中的同名 Gora 入口来自 `toolchain/gorac.gr`。

- **安装**　保留整个目录，包括 `internal/llvm`。无需设置仓库根路径，按宿主系统和架构选包。旧版第二个 `emit` 根目录参数和 `--target` 不再使用。应用二进制可单独部署。
- **命令**　移除 `--backend=go` 和 `--backend=native`。`check/emit/build/run` 暂接受 `--backend=llvm`。显式传入 `-o` 时写入指定路径。默认输出 `program` 或 `server`，Windows 默认追加 `.exe`。程序参数放在 `run FILE.gr --` 后。
- **检查与输出**　`--lang=zh` 选择中文源码首错，位置包括字节偏移。`fmt --check` 发现差异返回 1，`fmt -w` 原地更新。`ir` 的调试 JSON 为 `{"version":1,"modules":[...]}`，按依赖顺序输出 Gora 的 Action 和 Step，最后一项是入口。旧版 Go JSON 消费者需更新。`emit` 只生成宿主 LLVM IR。
- **开发与恢复**　`dev` 使用回环地址，重启可能短暂中断连接。用同一版归档重建，保留可信校验清单和完整副本。独立链没有旧后端回退。后续正式切换仍需在移除旧路径后复验。

## 将发生的变化

| 1.x 使用方式 | v2.0.0 目标 | 项目需要调整的地方 |
| --- | --- | --- |
| 默认使用 Go 版 `gorac`，另行构建 `gorac-gr` | 唯一的 `gorac` 由 Gora 编写，使用 LLVM | 安装同一平台的新编译器，应用构建脚本直接调用 `gorac` |
| `--backend=go` 或 `--backend=native` | 退役 Go 和 C++17 后端，移除这两个选择，显式报错 | 在切换到 v2 后去掉后端选择，删除自动回退逻辑 |
| `gorac emit app.gr` 输出 Go，原生模式输出 C++17 | `emit` 输出 LLVM IR，`ir` 仍用于查看 Gora IR | 只需可执行文件时改用 `gorac build app.gr -o app`。消费生成代码的工具要改为处理 `.ll` |
| `go build`、`CXX`、Go 运行时模板和 C++17 头文件 | 由新驱动负责 LLVM 代码生成和链接 | 按对应系统安装声明的工具和库。先验证新构建，再从 CI 移除旧依赖 |
| 固定下载旧 Release 的归档或校验文件 | 仅保留历史 Git 标签和源码记录 | 切换前自行保存所需归档、校验值和构建环境，自动化改为按受支持版本取包 |

Gora 项目弃用的是旧编译器实现和转译后端。LLVM 原型目前通过 Clang 生成机器码，系统链接器、SDK 和运行库仍可能是必需依赖。具体依赖按平台随候选包公布。

## 现在可以做的准备

1. 记录 `gorac version`、平台、构建命令与运行时输入。查找构建脚本中的 `--backend`、`gorac-gr`、`.go`、`.cpp`、`go build` 和固定 Release 地址。
2. 保存基准结果。命令行工具记录标准输出、标准错误、退出码与文件内容。服务记录状态码、关键响应头、正文、模板转义和静态文件范围请求。
3. 以[当前源码](../README.md#从源码构建)试跑下列命令。前两步可在没有 Clang 的环境中完成。最后一步应输出 `42`。

```sh
./bin/gorac --backend=llvm check examples/modules.gr
./bin/gorac --backend=llvm emit examples/modules.gr > modules.ll
./bin/gorac --backend=llvm run examples/modules.gr
```

用自己的入口替换示例时，E089 表示当前原型尚不支持该特性。记录最小输入，并对照[里程碑](../ROADMAP.md#开发顺序)。迁移期间完整应用仍可使用 1.x 的 Go 或 C++17 后端。

## 切换验收

候选版可用后，在独立目录用相同输入复测，核对构建失败时的旧产物、错误位置和资源边界。站点还需移走构建时的资源副本，测试部署和 `dev` 热重载。升级前确认 CI 能从受支持的引导材料恢复，无需读取历史 Release。

v2.0.0 正式发布起，所有更早版本停止维护。旧版安装、缺陷和安全修复不再回移。升级后仍可复现的问题按[支持政策](../SUPPORT.md)报告。历史源码见 [Git 标签](https://github.com/goralang/Gora/tags)，标签不包含已删除的发布附件。
