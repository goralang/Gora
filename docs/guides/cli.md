# 命令行与文件

[全部示例](../EXAMPLES.md) · [安装与构建](../../README.md)

## 试用字段标注

在解压目录运行 [fields.gr](../../examples/fields.gr)。`fields.gr` 和 `diagnostics.gr` 也可用 [LLVM](llvm.md) 运行。需要文件或命令行参数的示例请使用默认后端或 [C++17 后端](native.md)。

```sh
./gorac check examples/fields.gr
./gorac run examples/fields.gr
```

两行输出分别是 `你好 2 false` 和 `Gora 4 false`。`Span(0, 2)` 按声明顺序传参，`Span { end: 6, start: 2 }` 按字段名传参。区间按码点计数。`Token` 同时使用三种标注和未标注的 `note`，只有 `note` 可以接收 `none`。把副本中的 `Span(0, 2)` 改为 `Span("0", 2)`，运行 `check` 可看到 E071 定位到 `"0"`。

## 传递带位置的诊断

[diagnostics.gr](../../examples/diagnostics.gr) 通过 `read_word` 转发 `word` 的结果。成功值 `Token` 和错误值 `Diagnostic` 都包含一个 `Span`，用于保存调用者提供的字节范围。

```sh
./gorac check examples/diagnostics.gr
./gorac run examples/diagnostics.gr
```

```text
abc 11 14
empty 缺少单词 11 11
```

在副本中将 `t.text` 改为 `t.message`，运行 `check` 会得到 E029。将 `read_word` 的错误类型单独改为 `string`，它转发的错误与声明不符，检查会报告 E075。这里使用固定位置。下面的例子从文本中计算位置。

## 从文件计算 UTF-8 字节范围

在解压目录构建并运行 [positions.gr](../../examples/positions.gr)。

```sh
work=$(mktemp -d)
./gorac build examples/positions.gr -o "$work/positions"
printf '// 中😀\nabc' > "$work/input.txt"
"$work/positions" "$work/input.txt"
# word abc 11 14 2 1
```

末尾四个数字依次是起始字节、结束字节（不含）、起始行和起始列。注释连同换行占 11 个字节，`abc` 的字节范围是 `[11, 14)`。行列从 1 开始，列按码点计算。下面两个例子都返回退出码 1。

```sh
printf '// 中😀\n  @' > "$work/input.txt"
"$work/positions" "$work/input.txt"
# unexpected @ 13 14 2 3
printf '// 中😀\n' > "$work/input.txt"
"$work/positions" "$work/input.txt"
# eof 11 11 2 1
```

### 用多文件版本复现同一结果

在发布包解压目录运行下列命令。[入口](../../examples/positions/main.gr)读取文件并设置退出码，[扫描模块](../../examples/positions/scan.gr)导入 `std/text` 并返回 `result[model.Token, model.Diagnostic]`，[类型模块](../../examples/positions/model.gr)定义两种结果共用的 `Span`。

```sh
work=$(mktemp -d)
./gorac build examples/positions/main.gr -o "$work/positions"
printf '// 中😀\nabc' > "$work/input.txt"
"$work/positions" "$work/input.txt"
# word abc 11 14 2 1
```

可以用上面的 `unexpected` 和 `eof` 输入继续测试。列号按 `text.rune_count` 计算，字节范围按 `text.byte_len` 计算，`text.split` 用于拆分行和单个码点。标准库随编译器提供，默认构建使用本地 Go 工具链和三个 `.gr` 文件。

两个版本都接受一个不超过 64 KiB 的 UTF-8 文件。它跳过空格、制表符、回车、换行和 `//` 行注释，读取第一个 ASCII 标识符后停止。首字符必须为英文字母或下划线，后续还可包含数字。只检查这一种词法单元，数字开头、标点和引号等字符都按 `unexpected` 报告。找到标识符返回 0，遇到意外字符、文件结尾、输入过大或读取失败返回 1，参数数量错误返回 2。

## 运行命令行工具

[copy.gr](../../examples/copy.gr) 将 `--` 后的两个路径作为输入和输出。用临时目录验证按码点计数和文件内容。

```sh
work=$(mktemp -d)
printf '你好Gora' > "$work/input.txt"
./gorac run examples/copy.gr -- "$work/input.txt" "$work/output.txt"
cmp "$work/input.txt" "$work/output.txt"
```

程序应报告复制了 6 个码点，`cmp` 成功时没有输出。省略两个路径会打印用法并返回退出码 2。文件读写失败返回 1。
