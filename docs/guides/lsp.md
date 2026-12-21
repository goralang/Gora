# 在编辑器中使用 Gora

从 2.1.1 起，`gorac lsp` 提供实验性的本地[语言服务协议](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.17/specification/)支持。语言规则和诊断来自当前 SDK 的 Gora 编译器。协议适配器使用 Python 3.10+ 标准库，无需安装 pip 包。普通编译、链接和已生成的程序不需要 Python。

## 连接 VS Code

1. 完整安装 [SDK](llvm.md)，确认 `gorac version`。Linux 和 macOS 用 `python3 --version`，Windows 用 `python --version`。编辑器找不到解释器时，在启动编辑器前将 `GORA_PYTHON` 设为解释器的绝对路径。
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

## 验证和限制

打开 [modules.gr](../../examples/modules.gr)，把光标放在 `twice` 上查看签名并跳到库。把 `21` 换成 `bad`，未保存时应出现 E011。撤销并格式化，确认错误消失。

| 功能 | 范围 |
| --- | --- |
| 诊断 | 本地 file URI，全量同步，UTF-16 位置。打开、编辑、保存和关闭时检查。按入口报告首个错误，普通检查成功后才可能报告首条警告 |
| 未保存文件 | 打开的源码写入私有临时目录，导入优先用快照。未打开的依赖、模板和资源从磁盘读取。检查不执行用户程序 |
| 导航 | 函数、类型、导入和常见局部绑定的悬停、定义。按导入别名补全，文档符号包含路由。编辑中的不完整语法可能只有词法补全 |
| 引用与重命名 | 查找已打开或已加载模块中的函数调用。重命名仅限私有非 main 函数，目标须为未占用的标识符。不扫描整个工作区 |
| 格式化 | 通过 `gorac fmt` 返回全文编辑，是否写盘由编辑器决定。语法错误时不返回修改 |

服务串行处理消息，单帧上限 16 MiB。打开大量文件时检查可能变慢。尚未提供增量同步、调试或全工作区重构。遇到模块根目录歧义时，用 [`gorac check`](../spec/02-compiler.md) 检查保存后的入口。
