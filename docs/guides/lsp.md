# 在编辑器中使用 Gora

从 2.1.1 起，`gorac lsp` 提供实验性的本地[语言服务协议](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.17/specification/)支持。语言规则和诊断来自当前 SDK 的 Gora 编译器。主分支以 Gora 实现协议、索引和编辑功能，直接在编译器进程内运行，无需 Python 或 Clang。已发布的 2.1.1 使用旧适配器，需要 Python 3.10+，仅支持全文同步。

## 连接 VS Code

1. 完整安装 [SDK](llvm.md)，确认 `gorac version`。使用 2.1.1 旧包时可设置 `GORA_PYTHON` 指定解释器路径。新服务忽略该变量。
2. 已安装 Gora 薄客户端时，在用户设置 JSON 中配置如下。两处路径都换成实际的绝对路径。Windows 可用 `C:/Users/用户名/AppData/Local/Programs/Gora/gorac.exe`。
3. 重新加载窗口，打开可信工作区中的 `.gr` 文件。其他编辑器也可直接启动相同命令，使用标准输入输出传输。

```json
{
  "gora.compilerPath": "/usr/bin/gorac",
  "gora.serverPath": "/usr/bin/gorac",
  "gora.serverArgs": ["--lang=zh", "lsp", "--stdio", "--warn-types"]
}
```

`--stdio` 可省略。去掉 `--warn-types` 可关闭 W001。若想回到薄客户端的 CLI 模式，清空 `gora.serverPath` 后重载。不要把版本检查脚本的输出混入协议流。在终端直接执行 `gorac lsp` 会等待客户端消息。

## 项目依赖

打开[项目](projects.md)的 `src/main.gr`，在 `import math "pkg/calc"` 对应的 `math.twice` 上试用补全、悬停和跳转。服务与命令行共用 `gora.toml`、`gora.lock` 及校验逻辑，读取本地缓存或 `vendor`。未保存的库编辑优先于磁盘文本。服务不会获取 Git 依赖、改写清单或执行测试。

使用[本地成员引用](projects.md#引用本地成员)时，可以从调用方跳到目标成员的 `src/lib.gr`。目标成员未保存的源码也参与诊断。修改 `gora.work` 后请发送文件变化通知或重新打开入口。

新增依赖后请在项目根目录执行 `gorac install`。客户端发送 `workspace/didChangeWatchedFiles` 时会重新检查打开的文档。客户端未发送通知时，请保存或重新打开入口。

## 验证和限制

打开 [modules.gr](../../examples/modules.gr)，把光标放在 `twice` 上查看签名并跳到库。把 `21` 换成 `bad`，未保存时应出现 E011。撤销并格式化，确认错误消失。

| 功能 | 范围 |
| --- | --- |
| 诊断 | 本地 file URI，按 UTF-16 位置增量同步，也接受全文替换。按顺序应用同一批编辑，忽略过期版本和切断代理对的范围。打开、编辑、保存和关闭时检查。按入口报告首个错误，普通检查成功后才可能报告首条警告 |
| 未保存文件 | 打开的源码保留在内存，导入优先用快照。成功检查的入口记录实际依赖，编辑无关文件时复用结果。未打开的依赖、模板和资源从磁盘读取。检查不执行用户程序 |
| 导航 | 函数、类型、导入和常见局部绑定的悬停、定义。按导入别名补全，文档符号包含路由。编辑中的不完整语法可能只有词法补全 |
| 引用与重命名 | 查找已打开或已加载模块中的函数调用。重命名仅限私有非 main 函数，目标须为未占用的标识符。不扫描整个工作区 |
| 格式化 | 复用 `gorac fmt` 的格式化器返回全文编辑，是否写盘由编辑器决定。语法错误时不返回修改 |

服务串行处理消息，单帧上限 16 MiB。打开大量文件时检查可能变慢。每次重新解析已修改的文件。单独打开引用上级目录的库时，需同时打开入口才能确定根目录。尚未提供调试或全工作区重构。遇到模块根目录歧义时，用 [`gorac check`](../spec/02-compiler.md) 检查保存后的入口。
