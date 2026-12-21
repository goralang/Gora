# 源码工具与格式化

[全部示例](../EXAMPLES.md) · [安装与构建](../../README.md)

## 用 gorafmt 格式化单个文件

只需格式化普通源码时，直接运行 `./gorac fmt examples/modules.gr`。下面的步骤还会构建并验证用 Gora 编写的工具，属于 [LLVM 自举的测试输入](../design/llvm.md)。

1.x 发布包包含 [gorafmt](../../examples/gorafmt/main.gr) 的入口和库源码。以下命令在解压目录执行，需要本机 Go 1.22+。在源码仓库可将 `./gorac` 换成 `go run ./cmd/gorac`。构建完成后，`gorafmt` 可以单独复制到其他目录运行。

```sh
work=$(mktemp -d)
./gorac build examples/gorafmt/main.gr -o "$work/gorafmt"
printf '// 中文😀\r\nmain()=>{let~ n= - 2 // 数值\r\nprint("a // b",n+1)}' > "$work/input.gr"
"$work/gorafmt" "$work/input.gr" > "$work/formatted.gr"
cat "$work/formatted.gr"
"$work/gorafmt" --check "$work/formatted.gr"
"$work/gorafmt" --check examples/gorafmt/main.gr
```

预期输出如下，两个检查命令都应静默退出并返回 0。

```gora
// 中文😀
main() => {
    let~ n = -2 // 数值
    print("a // b", n + 1)
}
```

`--check` 遇到格式差异时只输出输入路径并返回 1。语法错误或读取失败也返回 1，诊断写入标准错误，标准输出为空。参数错误返回 2。两种模式均只读，重定向时请使用不同的输出路径。批量检查和原地写回继续使用 `gorac fmt`。

## 查看词法单元与还原原文

在发布包解压目录构建[词法查看工具](../../examples/gorafmt/tokens.gr)。它用 [Gora 词法器](../../examples/gorafmt/lexer.gr)扫描单个 UTF-8 文件，不解析语句，也不加载被扫描文件的依赖。

```sh
work=$(mktemp -d)
./gorac build examples/gorafmt/tokens.gr -o "$work/tokens"
printf '// 中😀\r\nlet~ a="a // b"' > "$work/input.gr"
"$work/tokens" "$work/input.gr"
```

各列依次为种类、起始字节、结束字节（不含）、起始行、起始列和原文。最后一列用竖线标出边界，反斜杠、CR、LF 和制表符以转义形式显示。

```text
comment 0 11 1 1 |// 中😀\r|
space 11 12 1 7 |\n|
word 12 15 2 1 |let|
symbol 15 16 2 4 |~|
space 16 17 2 5 | |
word 17 18 2 6 |a|
symbol 18 19 2 7 |=|
string 19 27 2 8 |"a // b"|
eof 27 27 2 16 ||
```

`--restore` 按顺序拼回所有片段，保留原始字节。下面的 `cmp` 成功时没有输出。

```sh
"$work/tokens" --restore examples/gorafmt/lexer.gr > "$work/copy.gr"
cmp examples/gorafmt/lexer.gr "$work/copy.gr"
```

两种模式均不修改输入。成功退出 0，参数错误退出 2。读取或扫描失败时退出 1，标准输出为空。词法错误写入标准错误，例如 `[E001] input.gr:1:22 [26, 27)`。原型的资源上限与对照方法见[格式化器设计](../design/gorafmt.md)。

## 原样输出源码和查看码点位置

在解压目录运行[源码扫描示例](../../examples/source.gr)，测试输入放在临时目录。

```sh
work=$(mktemp -d)
printf '中😀\r\nx' > "$work/input.gr"
./gorac run examples/source.gr -- "$work/input.gr" > "$work/copy.gr"
cmp "$work/input.gr" "$work/copy.gr"
./gorac run examples/source.gr -- --spans "$work/input.gr"
```

默认模式保留 CRLF 和末尾无换行的状态，`cmp` 成功时没有输出。`--spans` 模式按顺序输出每个码点的起始字节、结束字节（不含）、行和列，最后显示 EOF。

```text
char 0 3 1 1
char 3 7 1 2
char 7 8 1 3
char 8 9 1 4
char 9 10 2 1
eof 10 10 2 2
```

输入必须是最多 16 MiB 的 UTF-8 普通文件。读取失败时标准输出为空，原因写入标准错误，退出码为 1。参数数量错误退出 2。此示例只验证文本和位置，尚不判断语法或调整格式。
