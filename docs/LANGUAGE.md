# 认识 Gora

Gora 是一门编译型语言，适合写命令行工具和 HTTP 服务。源文件以 `.gr` 结尾。下面是一个完整的命令行程序，它统计一行文字中有几个名字。

```gora
main() => {
    let names = split("Ada,Lin,梅", ",")
    print(len(names), names[2])
}
```

保存为 UTF-8 编码的 `names.gr`。在解压目录打开终端，运行以下命令。Windows 使用 Developer PowerShell，将 `./gorac` 换为 `.\gorac.exe`。

```sh
./gorac check names.gr
./gorac run names.gr
```

检查成功时终端没有输出。运行后看到 `3 梅`。数组从 0 开始计数，所以 `names[2]` 是第三个名字。试着在末尾加上 `,Sam`，再看长度和第三项各有什么变化。

## 读懂一段程序

- `main()` 是命令行入口。`=>` 引出函数体，大括号把几条语句放在一起。行尾无需分号。
- `let` 给值起名。普通绑定不能重新赋值，需要累加时用 `let~`。
- `split` 按分隔符拆分字符串，`len` 求元素个数。`print` 用空格分开多个值，最后换行。
- 读取文件等可能失败的操作返回 `ok` 或 `err`，调用处用 `?` 分别处理两种情况。

## 从脚本到服务

| 要做的事 | 入口与示例 |
| --- | --- |
| 读取参数、复制文件 | `main()` 和 [copy.gr](../examples/copy.gr) |
| 跨文件复用函数 | `import`、`pub` 和 [modules.gr](../examples/modules.gr) |
| 返回 JSON | `app` 声明端口，`GET` 或 `POST` 声明路由，见 [main.gr](../examples/main.gr) |
| 渲染网页 | `view` 组织模板，`static` 打包静态文件，见 [site.gr](../examples/site.gr) |
| 并发处理一次请求 | `go` 启动任务，`chan()` 传递结果，见 [channels.gr](../examples/channels.gr) |

## 代码怎样运行

[编译器](../examples/gorac.gr)本身由 Gora 编写。`check` 检查源文件，`emit` 输出 LLVM IR，`build` 调用 Clang 和系统链接器生成本机程序。`run` 会先构建，再执行。普通程序构建完成后可以在兼容系统上独立运行。`dev` 用于本机调试服务。

继续阅读[语法教程](SYNTAX.md)，或查看[安装和编译环境](guides/llvm.md)、[示例目录](EXAMPLES.md)和[语言规范](spec/01-language.md)。
