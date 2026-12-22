# 从 1.x 迁移到 Gora 2.0

已经在使用 2.0 的项目请直接看[升级到 2.1 与回退](spec/04-compatibility.md#从-20-升级)。

v2.0.0 只提供 Gora 编写的 `gorac` 和 LLVM 后端。Go 版驱动、Go 与 C++17 生成器、旧模板和头文件已经移除。语言中的 `go { … }` 仍表示请求内并发任务。

## 切换构建

| 旧用法 | 2.0 用法 |
| --- | --- |
| `go build ./cmd/gorac`、另行构建 `gorac-gr` | 从源码运行 `sh toolchain/build.sh`（Windows 用 `.\toolchain\build.ps1`），或解压同平台归档 |
| `--backend=go`、`--backend=native`、`--backend=llvm` | 删除选择参数。旧参数返回 2 并提示迁移 |
| `emit` 生成 Go 或 C++17，手动传运行时根目录和 `--target` | `gorac emit app.gr > app.ll`，宿主运行时随包提供 |
| 依赖旧 `ir` 结构 | `gorac ir app.gr` 输出 `{"version":1,"modules":[...]}`，最后一项是入口。调试数据不作为稳定交换格式 |
| 调用其他编译工具链接生成的源文件 | `gorac build app.gr -o app`，Windows 显式指定 `app.exe`。Clang 路径由 `CLANG` 指定 |
| Go 工具链和模块缓存回退 | 保存完整归档与可信校验清单，使用[离线重建](guides/llvm.md#自举编译器) |

## 验证项目

先解压到新目录，核对 `gorac version` 与平台。保留原项目及运行结果，使用相同输入比较标准流、退出码、文件和 HTTP 响应。源码诊断首行带文件内 UTF-8 字节偏移。构建脚本应按错误码及位置判断错误。

`dev` 只监听 `127.0.0.1`。在测试副本上依次修改导入文件、模板和资源，确认错误编辑期间旧服务可用。部署前移走构建用的站点文件，用构建后的程序验证页面与静态资源。检查 MIME 类型、路径重定向和 CORS。运行时使用内置 MIME 表，路径清理使用 307。

## 旧版本维护截止点

所有早于 v2.0.0 的版本已停止维护，包括补丁与安全回移。旧版 GitHub Release 及其附件已移除，原下载地址不再提供二进制文件。历史源码仍可按 [Git 标签](https://github.com/goralang/Gora/tags) 获取。请将旧下载脚本切换到 [当前稳定版发布页](https://github.com/goralang/Gora/releases/latest) 及同版校验清单。
