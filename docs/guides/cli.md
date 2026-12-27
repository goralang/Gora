# 命令行与文件

[全部示例](../EXAMPLES.md) · [安装与构建](../../README.md)

## 检查端口配置

2.1 新增的 [config.gr](../../examples/config.gr) 接受一个 UTF-8 文件，内容为一条 `port=整数` 配置。

```sh
printf 'port = 08080\n' > settings.txt
./gorac run examples/config.gr -- settings.txt
```

成功输出 `port=8080`。改成 `port=0`，工具会输出 `settings.txt: port must be in 1..65535` 并退出 1。文件缺失、编码错误、格式错误、整数溢出也会保留各自原因。参数个数不对时退出 2。

- `load` 用 `let raw = read_file(file)?` 读取文件，失败时直接返回，避免对错误值继续解析。
- `parse` 先检查拆分后的字段数，只有两个字段时才检查键和值。`num.parse_int` 区分格式错误与溢出，随后单独校验端口范围。
- `main` 用显式匹配决定输出和退出码。这里需要给错误补上文件名，所以把错误交给入口处理。

## 读取 JSON 配置

2.3 版为同一工具增加了 `--json`。在 SDK 根目录运行，以下命令在当前终端设置 `GORA_CONFIG_DIR`。示例会在新建目录中写入 `settings.json`。

Linux 和 macOS 使用 Bash 或 Zsh。

```sh
export GORA_CONFIG_DIR="$(mktemp -d)"
printf '%s\n' '{"port":8080}' > "$GORA_CONFIG_DIR/settings.json"
./gorac run examples/config.gr -- --json
```

Windows 使用 PowerShell，写入不带 BOM 的 UTF-8 文本。

```powershell
$env:GORA_CONFIG_DIR = (New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))).FullName
[IO.File]::WriteAllText((Join-Path $env:GORA_CONFIG_DIR 'settings.json'), '{"port":8080}', [Text.UTF8Encoding]::new($false))
.\gorac.exe run examples/config.gr -- --json
```

成功输出 `port=8080`。`configured()` 读取环境变量，拼接固定文件名，用 `fs.read_limit` 限制在 65,536 字节内，再依次调用 `json.decode`、`json.get`、`json.as_int`。端口必须在 1 至 65535 之间。参见[环境与文件接口](../spec/03-api.md#环境变量与路径)和[严格 JSON](../spec/03-api.md#严格-json)。

2.9 的[入库汇总](../EXAMPLES.md#入库汇总)按首次有效的货号顺序给出数量。先运行 `./gorac run examples/receiving/main.gr -- examples/receiving/valid.json`，再换成 `sample.json`。字段拼写错误会使退出码变为 1，报告仍保留其他有效行。

2.10 的 `./gorac run examples/receiving/rank.gr -- examples/receiving/rank.json` 会输出[入库排名](../EXAMPLES.md#入库排名)。有一行数量为负，因此程序打印其余行的排名后以 1 退出。把输入换成 `rank-valid.json` 可验证成功退出。

2.8 的[库存预检](../EXAMPLES.md#库存预检)把有效记录和问题列表分开放在 `valid` 和 `issues` 中。使用 `json.get_int_or(row, "quantity", 1)` 时，缺少数量默认按一件计，写成 `0` 会保留，写成 `null` 会报错。脚本可同时读取标准输出和退出码。发现不合格记录时，程序会先输出整份报告，再以 1 退出。

对由对象组成的 JSON 数组，可以像[按行采样](../EXAMPLES.md#按行采样)那样逐行读取。2.7 的 `json.get_int(row, "id")` 会区分缺键和类型错误。每次先检查各字段，再把构造好的 `Reading` 追加到数组。试着把示例文件里的一个 `id` 改为带引号的数字，查看行号和错误原因。

需要读入一列值时，2.6 的[批量采样示例](../EXAMPLES.md#批量采样)演示了怎样通过 `json.as_ints` 等函数得到带元素类型的数组，并把字段名加在错误下标之前。

| 输入 | 错误原因 |
| --- | --- |
| 未设置目录或设置为空 | `environment variable not found` 或 `empty path` |
| 缺文件、无权限、超限 | `file not found`、`permission denied` 或 `file too large` |
| `{}` 或 `{"port":null}` | `missing JSON field` 或 `expected JSON integer` |
| `{"port":80,"port":81}` | `duplicate JSON key` |

失败退出 1，JSON 模式仅打印 `--json` 和原因。错误中不会回显环境变量内容、目录名或原始配置。结束后可在 Bash 或 Zsh 执行 `unset GORA_CONFIG_DIR`，在 PowerShell 执行 `Remove-Item Env:GORA_CONFIG_DIR`。

## 试用字段标注

在解压目录运行 [fields.gr](../../examples/fields.gr)，观察命名字段与基础类型的输出。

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

两个版本都接受不超过 64 KiB 的 UTF-8 文件。扫描跳过空白和 `//` 行注释，读取第一个 ASCII 标识符后停止。位置扫描按 Unicode 码点计算列号，按 UTF-8 字节数计算文件范围。`text.rune_count` 与 `text.byte_len` 的差别见[语言规范](../spec/01-language.md)。

## 运行命令行工具

[copy.gr](../../examples/copy.gr) 将 `--` 后的两个路径作为输入和输出。用临时目录验证按码点计数和文件内容。

```sh
work=$(mktemp -d)
printf '你好Gora' > "$work/input.txt"
./gorac run examples/copy.gr -- "$work/input.txt" "$work/output.txt"
cmp "$work/input.txt" "$work/output.txt"
```

程序应报告复制了 6 个码点，`cmp` 成功时没有输出。省略两个路径会打印用法并返回退出码 2。文件读写失败返回 1。
