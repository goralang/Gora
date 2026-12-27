# 内置函数、标准库与服务接口

按名称查 [文本与集合](#文本与集合)、[稳定排序](#稳定排序)、[错误与整数](#错误与整数)、[浮点转换](#浮点转换)、[命令行与文件](#命令行与文件)、[环境变量与路径](#环境变量与路径)、[严格 JSON](#严格-json)、[时间、数学与随机数](#时间数学与随机数)、[结构化日志](#结构化日志)、[字节缓冲区](#字节缓冲区)、[数据编码](#数据编码)、[路由](#路由与响应)、[通道](#请求内并发)、[HTML](#html-模板)。完整语法见[语言规范](01-language.md)。

不带前缀的调用可直接使用。`num.parse_int` 需要在文件开头写 `import num "std/num"`，其余模块同理。表中的 `T` 表示值类型，`[T]` 表示数组，`R(T)` 表示成功得到 T、失败得到字符串的结果值。数组简记中，`[int]` 和 `[string]` 从 2.4 起可直接用作[函数参数或普通返回值的标注](01-language.md#一维数组标注)。`语句` 表示不能拿返回值继续计算。

除非另有说明，类型、下标、算术和资源错误不会自动变成 `err`。已知错误在检查或静态求值时报告，动态错误使 CLI 退出 1 或请求返回 500。按[诊断代码](02-compiler.md#运行时诊断)定位。下面的短例可放进 `main() => { … }`，服务片段放进 `app 8080 { … }`。

## 文本与集合

| 调用 | 返回值与边界 | 示例 |
| --- | --- | --- |
| `len(s)`、`len(xs)`、`len(d)` | int，字符串码点数、数组元素数、字节缓冲区的字节数或字典的键数（2.9 起） | `len("中😀")` 得 2 |
| `byte_len(s)`、`text.byte_len(s)` | int，UTF-8 字节数 | `byte_len("中😀")` 得 7 |
| `text.rune_count(s)` | int，只接收字符串 | `text.rune_count("中")` 得 1 |
| `text.byte_slice(s, a, b)` | string，半开字节范围，越界或切断码点触发 E034 或 R002 | `text.byte_slice("中😀", 3, 7)` 得 `"😀"` |
| `split(s, sep)`、`text.split(s, sep)` | [string]，空分隔符按码点拆分 | `split("甲,乙", ",")` 得 `["甲", "乙"]` |
| `join(xs, sep)` | string，数组成员须为字符串 | `join(["a","b"], "/")` 得 `"a/b"` |
| `trim(s)`、`lower(s)`、`upper(s)` | string，分别去除两端空白、转小写、转大写 | `lower(trim(" Hi "))` 得 `"hi"` |
| `contains(s, sub)`、`starts_with(s, prefix)`、`ends_with(s, suffix)` | bool，子串、前缀、后缀匹配 | `ends_with("a.gr", ".gr")` 为真 |
| `replace(s, old, new)` | string，替换全部不重叠的匹配 | `replace("aaa","aa","b")` 得 `"ba"` |
| `is_alpha(ch)`、`is_digit(ch)` | bool，恰好一个 Unicode 字母或十进制数字 | `is_digit("23")` 为假 |
| `push(xs, x)` | 新数组，保留原数组 | `push([1], 2)` 得 `[1, 2]` |
| `dict.new()` | 空字典，键为字符串 | `let~ d = dict.new()` |
| `dict.has(d, key)` | bool，区分键不存在与值为 `none` | `d["a"] = none` 后 `dict.has(d, "a")` 为真 |
| `dict.get_or(d, key, fallback)` | 2.9 版。取已有值或缺键默认值 | `dict.get_or(d, "x", 0)` |
| `dict.keys(d)` | [string]，首次插入顺序的快照 | `loop k in dict.keys(d) { print(k) }` |

`std/text` 的字节切片适合处理编译器偏移。普通 `s[i]` 和 `s[a..b]` 按码点，数组按元素，从零计数。`d[key]` 缺键返回 `none`。只有局部 `let~` 数组和字典允许索引写入。数组用 `xs[] = x` 追加。参见[字典示例](../../examples/dict.gr)。

## 稳定排序

2.10 起，在文件顶部写 `import sort "std/sort"`。参数只求值一次，返回新数组。原数组及其已有别名都保持原值。结果里的相等元素按输入顺序排列，降序同样如此。

| 调用 | 结果 | `xs = [5, 5, 7, 1]` |
| --- | --- | --- |
| `sort.asc(xs)` | 升序值，保留元素类型 | `[1, 5, 5, 7]` |
| `sort.desc(xs)` | 降序值，保留元素类型 | `[7, 5, 5, 1]` |
| `sort.indices(xs)` | 升序排列的原下标，类型为 `[int]` | `[3, 0, 1, 2]` |
| `sort.indices_desc(xs)` | 降序排列的原下标，类型为 `[int]` | `[2, 0, 1, 3]` |

- 每次传入一个数组，元素全为 `int`、全为 `float` 或全为 `string`。空数组返回空数组。对单元素数组取下标得到 `[0]`。
- 数值按大小比较，支持完整的有符号 64 位整数范围。`-0.0` 与 `0.0` 相等，稳定排序保留各自的位模式。整数和浮点数混合时需要调用者先统一类型。
- 字符串按 UTF-8 字节的字典序比较，公共前缀相同时短串在前。比较区分大小写，保留内嵌零字节，不做本地化或 Unicode 规范化。
- 对记录排序，先按原顺序提取数量等键，再按[返回的下标](01-language.md#按排序后的下标遍历)访问原记录。直接传入记录、布尔值、`none`、字典或子数组组成的非空数组会报错。
- 非数组实参在检查时可报 E014，已知元素不支持或类型混杂时可报 [E100](02-compiler.md#定位与错误码)。传入动态值时，静态求值会检查实际值，原生执行失败则报 [R001](02-compiler.md#运行时诊断) 并停止当前程序或请求。

排序使用稳定归并。长度为 `n` 时，比较次数为 `O(n log n)`，额外存储为 `O(n)`。长字符串比较的耗时还与公共前缀长度有关。静态求值和 HTTP 请求的累计预算包含结果数组。两个及以上元素还需要每项 8 字节的临时下标空间。比较字符串时即使只返回下标，也会计入每个字符串的字节数，重复引用按出现次数计算。

## 字典的缺键与空值

从 2.9 起，`dict.get_or(d, key, fallback)` 从左到右各执行一次三个实参表达式。即使命中也会计算默认值。仅在缺键时返回默认值，读取不会插入条目。字典可以混合保存不同类型的值，因此返回值按实际选中的类型使用。字典参数或字符串键类型不符时，静态检查报 E014，动态值在执行时触发 R001。

```gora
import dict "std/dict"

main() => {
    let~ d = dict.new()
    d["a"] = none
    d["b"] = false
    print(dict.get_or(d, "a", 7), dict.get_or(d, "b", true))
    print(dict.get_or(d, "c", 7), len(d))
}
```

结果为 `none false` 和 `7 2`。同样的规则会保留 `0` 和空字符串。如果构造默认值很昂贵或有副作用，可用 `dict.has` 分支控制求值。外部输入需要整数校验时，使用[严格 JSON 读取](#缺键时使用默认值)并处理 `err`。例如 JSON 字段 `quantity` 为 `null` 时，`json.get_int_or` 返回类型错误，`dict.get_or` 则原样取出 `none`。

## 错误与整数

| 调用 | 返回值 | 边界和示例 |
| --- | --- | --- |
| `ok(x)`、`err(e)` | result 的成功或失败分支 | `ret err("empty")` 返回给调用者，程序仍可继续 |
| `num.parse_int(s)` | R(int) | `"+07"` 得 `ok(7)`。只允许可选正负号和 ASCII 十进制数字。格式错误为 `invalid integer`，超出 int64 为 `integer overflow` |
| `num.format_int(n)` | string | `num.format_int(-3)` 得 `"-3"`，无多余前导零 |

在有 `result[T, E]` 标注的函数里，`let n = expr?` 对右侧求值一次。成功时绑定载荷，失败时从当前函数原样返回错误，包括在循环中。内外错误类型须相同。要改写错误、选择默认值或转换 HTTP 状态，在调用点显式匹配两支。`?` 不能给一般表达式、重新赋值或路由中的声明做错误传播。对比[配置解析](../../examples/config.gr)与[路由匹配](../../examples/results.gr)。

## 浮点转换

2.3 版使用 `import num "std/num"`。以下接口也可在静态路由中使用。

| 调用 | 返回值 | 边界和示例 |
| --- | --- | --- |
| `num.parse_float(s)` | R(float) | `"+1.25e-1"` 得 `ok(0.125)`。可带正负号，也接受整数字符串。按最近值舍入。空白、前导零、NaN、Inf 和格式错误返回 `invalid float`。超范围为 `float overflow`，非零舍入到零为 `float underflow` |
| `num.format_float(x)` | string | `-0.0` 得 `"-0.0"`，`1.0` 得 `"1.0"`。重新解析保留全部位 |
| `num.to_float(n)` | R(float) | 只接受精确可表示的 int。`9007199254740993` 返回 `inexact integer`，`9007199254740994` 可精确转换 |
| `num.to_int(x)` | R(int) | `-0.0` 得 `ok(0)`。超出 int64 返回 `integer overflow`，否则有小数部分返回 `fractional float` |
| `num.checked_float(op, a, b)` | R(float) | 两个操作数都为 float。支持 `+`、`-`、`*`、`/`。失败返回 `division by zero`、`float overflow`、`float underflow` 或 `invalid float operation` |
| `num.float_bits(x)` | int | 按有符号 int64 读取位模式。`5e-324` 得 `1`，`-0.0` 得最小 int64 |

若输入代表必须精确保留的整数，先调用 `parse_int`，再调用 `to_float`。直接解析十进制浮点文本会按 [binary64 规则](01-language.md#浮点数)舍入。

## 命令行与文件

| 调用 | 返回值 | 边界和示例 |
| --- | --- | --- |
| `args()` | [string] | `gorac run tool.gr -- a b` 得 `["a","b"]`，不含程序名 |
| `print(values...)` | 语句 | `print("n", 3)` 输出 `n 3` 和换行 |
| `exit(code)` | 终止 CLI | `exit(2)`。范围 0 至 255，越界报 R005 |
| `io.read_line()` | R(string) | 读取标准输入，去掉 LF 或 CRLF。末行不必有换行，读完后返回 `err("end of input")` |
| `io.read_exact(bytes)` | R(string) | 精确读取 0 至 16 MiB 字节。`io.read_exact(3)` 可读一个“中”。短读返回 `end of input`，已读字节被消费 |
| `io.write_stdout(s)`、`io.write_stderr(s)` | R(none) | `io.write_stderr("bad\n")` 不自动换行，失败前可能已部分写入 |
| `read_file(path)`、`write_file(path, s)` | R(string)、R(none) | UTF-8 普通文件，最多 16 MiB。`read_file("a.txt")` 按工作目录解析 |
| `fs.read_dir(path)` | R([string]) | `fs.read_dir(".")` 返回按 UTF-8 字节排序的直接子项名称，排除 `.` 和 `..`，最多 65,536 项 |
| `fs.from_uri(uri)` | R(string) | `file:///tmp/a%20b.gr` 解为 `/tmp/a b.gr`。接受空主机或 localhost，拒绝远程主机、上级路径、查询和片段 |
| `fs.to_uri(path)` | R(string) | `C:/a b.gr` 转为 `file:///C:/a%20b.gr`。要求绝对路径，转换不检查文件是否存在 |
| `fs.read_lines(path)` | R([string]) | LF 或 CRLF，最多 65,536 行、16 MiB。空文件返回空数组 |
| `fs.write_lines(path, lines)` | R(none) | `fs.write_lines("a.txt", ["a","b"])` 写出 `a\nb\n`，最多 16 MiB |
| `fs.read_local(root, path)` | R(string) | `fs.read_local(".", "lib/a.gr")` 拒绝上级路径、大小写不符与符号链接，最多 16 MiB |
| `fs.read_tree(root, dir, excluded)` | R([条目]) | `fs.read_tree(".", "assets", [])` 返回 `[相对名, Base64, 字节数]` 的数组。排除路径相对 root，最多 4096 个文件、16 MiB |

2.2 新增的两种标准输入读取共享缓冲区。单次最多 16 MiB，非法字节返回 `invalid UTF-8`。文件操作失败返回错误字符串。两种写文件操作都先写同目录临时文件，再替换目标，覆盖原内容。不要依赖替换操作保留原文件的全部权限和元数据。`std/io`、`std/fs`、`args` 和 `exit` 用于 CLI。HTTP 中 `read_file`、`write_file` 仅接受字面量路径。见[文件复制工具](../../examples/copy.gr)。

## 环境变量与路径

**2.3 版，限命令行**。使用 `import env "std/env"`、`import path "std/path"` 和 `import fs "std/fs"`。HTTP 服务在入口或导入的模块中调用这些接口均报 E044。检查、生成 IR 和构建不会执行应用的环境或文件操作。

| 调用 | 返回值 | 行为 |
| --- | --- | --- |
| `env.get(name)` | R(string) | 读取进程继承的环境。缺失返回 `environment variable not found`，已设置的空值返回 `ok("")`。不修剪空白 |
| `env.has(name)` | R(bool) | 缺失得 `ok(false)`，存在且为空也得 `ok(true)`。与 `get` 共用名称、编码和长度校验 |
| `path.cwd()` | R(string) | 当前工作目录，使用系统绝对路径 |
| `path.abs(p)`、`path.is_abs(p)` | R(string)、R(bool) | 相对路径按进程工作目录转为绝对路径，或仅判断是否为绝对路径 |
| `path.clean(p)` | R(string) | 合并重复分隔符，消去 `.` 和可折叠的 `..`。相对路径保留前导 `..`，绝对路径停在根目录 |
| `path.join(base, rel)` | R(string) | 拼接后清理。`path.join("a/b", "../c")` 得 `ok("a/c")`。第二项为绝对路径时返回 `expected a relative path` |
| `path.dir(p)`、`path.base(p)` | R(string) | 先清理，再取父目录或末段。单个文件的父目录为 `.`，根目录的末段为空 |
| `path.ext(p)` | R(string) | `a.tar.gz` 得 `".gz"`，`.env` 和无扩展名的路径得空字符串 |

环境变量只读。名称不能为空，不能含 `=` 或零字节，上限 1,024 个 UTF-8 字节。值最多 16,384 个 UTF-8 字节。非法名称、过长名称、超长值和编码错误分别返回 `invalid environment name`、`environment name too long`、`environment value too large`、`invalid UTF-8`。名称是否区分大小写遵循操作系统。

路径输入和清理结果各限 32,768 个 UTF-8 字节。空路径、零字节和超限分别报 `empty path`、`invalid path`、`path too long`。Windows 识别盘符根和 UNC 共享根，可用 `/` 或 `\`，输出统一用 `/`。拒绝 `C:dir`、缺盘符的 `\dir` 和设备路径。Unix 以 `/` 开头表示绝对路径，反斜杠是普通字符。实际文件系统可能有更低的长度限制。

路径清理只处理文本，不查文件、不解析符号链接。`join` 允许 `..` 离开基目录。处理不可信的相对文件名时应使用 [`fs.read_local`](#命令行与文件)，保持可信根目录及其内容稳定。

### 文件状态与限量读写

| 调用 | 返回值 | 行为 |
| --- | --- | --- |
| `fs.exists(p)` | R(bool) | 文件或目录不存在返回 `ok(false)`，权限和路径错误返回 `err` |
| `fs.kind(p)` | R(string) | 跟随链接检查目标，返回 `"file"`、`"directory"` 或 `"other"` |
| `fs.size(p)` | R(int) | 可读普通文件的字节数，不读取内容 |
| `fs.read_text(p)` | R(string) | UTF-8 普通文件，最大 16 MiB |
| `fs.read_limit(p, maxBytes)` | R(string) | 限制整份文件的字节数，范围 0 至 16,777,216，越界报 `invalid byte count`。恰好达到上限可读，超出返回 `file too large`，不返回截断前缀 |
| `fs.write_text(p, text)` | R(none) | 通过同目录临时文件替换目标，不创建上级目录。拒绝直接覆盖目录和符号链接 |

新接口区分 `file not found`、`permission denied`、`expected a regular file` 和 `invalid UTF-8` 等失败。错误文本不包含路径或文件内容。若只需要读取文件，直接处理读取结果即可，先检查存在性不能保证随后一定能打开。原有 `read_file`、`write_file` 和字节接口保留旧错误约定。

## 字节缓冲区

**2.3 版，限命令行**。`import b "std/bytes"` 和 `import fs "std/fs"` 后可按字节处理任意文件。每个缓冲区上限为 16 MiB。原有文本读写仍校验 UTF-8。

| 调用 | 返回值 | 行为 |
| --- | --- | --- |
| `b.from_text(s)` | bytes | 保留 UTF-8 字节。`len(b.from_text("中"))` 得 3 |
| `b.from_array(xs)` | R(bytes) | 每项都必须是 0 至 255 的整数。空数组有效，越界或混入其他类型时返回错误 |
| `b.to_text(raw)` | R(string) | 校验完整 UTF-8，保留零字节，编码错误返回 `err("invalid UTF-8")` |
| `b.concat(a, b)` | R(bytes) | 按顺序拼接，超过上限返回 `err("data too large")` |
| `fs.read_bytes(path)` | R(bytes) | 接受普通文件，保留所有字节。文件超限返回 `err("file too large")` |
| `fs.write_bytes(path, raw)` | R(none) | 通过临时文件替换目标，失败返回错误。传入文本前须先转为缓冲区 |

```gora
import fs "std/fs"

main() => {
    fs.read_bytes("input.bin") ? {
        ok(raw) => {
            print(len(raw))
            fs.write_bytes("copy.bin", raw) ? {
                ok(done) => { print("copied") }
                err(e) => { print(e) exit(1) }
            }
        }
        err(e) => { print(e) exit(1) }
    }
}
```

`raw[i]` 和 `loop x in raw` 取得无符号字节对应的整数。`raw[a..b]` 得到半开区间的缓冲区，可切开码点。越界报 R002。每次遍历一个字节消耗一次文本与字节共用的迭代预算，合计 16,777,216 次。缓冲区不可原地写入，`==` 按内容比较，`print` 只显示 `<bytes 长度>`。`data.kind` 返回 `"bytes"`，`data.encode` 拒绝直接编码。

当前缓冲区可通过未标注参数传递，不能直接用作数组元素、字典值、记录字段或签名中的内置类型。在服务中直接或间接调用以上接口报 E044。边界样例见[字节回归](https://github.com/goralang/Gora/blob/d5b6d1b382e7a90a41bbe3dc8559442b624580e1/scripts/testdata/llvm/bytes.gr)。

## 数据编码

`std/data` 用于命令行工具。`data.decode` 将有符号 64 位范围内的整数字面量解为 `int`。小数、指数写法和超范围整数的类型名为 `number`，`data.encode` 保留其原文，不能直接参与算术。要显式按浮点读取 JSON 的 `number`，先用 `data.encode` 取回原文，再交给 `num.parse_float`。编码 `float` 使用 `num.format_float` 的写法。`std/driver` 是编译器内部宿主接口，不适合作为应用依赖。

| 调用 | 返回值 | 边界和示例 |
| --- | --- | --- |
| `data.sha256(s)` | string | 2.2 新增。计算 UTF-8 字节的 SHA-256，返回 64 位小写十六进制文本 |
| `data.kind(x)` | string | `data.kind([])` 得 `"array"`。其余为 int、float、string、bool、none、dict、object、record、result 和 JSON 的 number |
| `data.encode(x)` | R(string) | `data.encode([1, none])` 编码为 JSON。支持标量、数组、字典、对象和记录，最多 16 MiB |
| `data.decode(raw)` | R(T) | `data.decode("[1,true,null]")` 得 `ok([1, true, none])`。对象为字典，重名键取最后值。最多 64 层容器，结构和内容共用 16 MiB 预算，语法错误返回 `invalid JSON` |
| `data.decode_string(raw)` | R(string) | `data.decode_string("\"a\"")` 得 `ok("a")`。输入必须是含引号的 JSON 字符串 |
| `data.render_html(pattern, fields)` | R(string) | `data.render_html("<p>{{.x}}</p>", d)` 用字典 d 渲染可信模板。模板、字段或大小不合法返回错误，最多 16 MiB |

## 严格 JSON

导入 `import json "std/json"`。2.3 版仅限命令行，见[读取 JSON 配置](../guides/cli.md#读取-json-配置)。**2.4 版**增加 [`json.request(req)`](../guides/http.md#严格读取请求体)，允许在服务及其导入的库中使用 `kind`、`get`、`at` 和四种 `as_*` 单值读取函数。**2.6 版**增加下表中的四种批量读取函数，命令行和服务均可使用。`decode` 和 `encode` 仍限命令行。

| 调用 | 返回值 | 行为 |
| --- | --- | --- |
| `json.request(req)` | R(T) | 仅限路由处理块。按 `json.decode` 的规则解析原始请求体，空正文返回 `invalid JSON`，非法编码返回 `invalid UTF-8`。根可以是任意 JSON 值 |
| `json.decode(raw)` | R(T) | 解码单个 JSON 文档，对象为字典，`null` 为 `none`。拒绝未配对的 UTF-16 代理项、尾随内容和解码后重名的键 |
| `json.encode(x)`、`json.kind(x)` | R(string)、string | 沿用 `data.encode` 的编码规则和 `data.kind` 的类型名。编码 `none` 得 `"null"`，JSON 数字原文可往返 |
| `json.get(obj, key)` | R(T) | 字典必须含指定键。缺失返回 `missing JSON field`，已有空值返回 `ok(none)` |
| `json.get_int(obj, key)`、`json.get_float(obj, key)` | R(int)、R(float) | 2.7 版。按 `as_int` 或 `as_float` 的精度规则读取对象字段 |
| `json.get_string(obj, key)`、`json.get_bool(obj, key)` | R(string)、R(bool) | 2.7 版。严格读取字符串或布尔字段 |
| `json.get_int_or(obj, key, fallback)`、`json.get_float_or(obj, key, fallback)` | R(int)、R(float) | 2.8 版。仅在缺键时读取默认值，仍检查数值精度 |
| `json.get_string_or(obj, key, fallback)`、`json.get_bool_or(obj, key, fallback)` | R(string)、R(bool) | 2.8 版。仅在缺键时读取默认值，保留已有的空字符串和 `false` |
| `json.at(xs, i)` | R(T) | 从 0 开始取数组元素，负数或越界返回 `invalid JSON index` |
| `json.as_string(v)`、`json.as_bool(v)` | R(string)、R(bool) | 严格读取对应类型。不会把 `"false"` 解释为布尔值 |
| `json.as_int(v)` | R(int) | 仅接受 int64 整数。`1.0`、`1e0`、`"1"` 都返回 `expected JSON integer` |
| `json.as_float(v)` | R(float) | int 走精确转换，小数和指数按 binary64 规则舍入，已有 float 直接返回。两种数值读取遇到超出 int64 的纯整数均报 `integer overflow` |
| `json.as_ints(xs)` | R([int]) | 每个元素按 `as_int` 读取，`[1, 2.0]` 返回 `err("at index 1: expected JSON integer")` |
| `json.as_floats(xs)` | R([float]) | 每个元素按 `as_float` 读取，`[1, 2.5]` 返回 `ok([1.0, 2.5])` |
| `json.as_strings(xs)` | R([string]) | 每个元素按 `as_string` 读取，保留顺序、重复和空字符串 |
| `json.as_bools(xs)` | R([bool]) | 每个元素按 `as_bool` 读取，只接受布尔值 |

例如 `R([int])` 表示 `result[[int], string]`。四种 `get_*` 都能在命令行和服务中使用。效果等同于先 `get`，成功后对取到的值调用相应的单值 `as_*`。仅接受字典和字符串键。传入记录或数组返回 `expected JSON object`。缺键返回 `missing JSON field`，键存在但值为 `null` 时返回对应的类型错误。要区分可选字段和显式空值，可继续用 `get`。错误本身不含键名或输入内容，见[按行采样](../EXAMPLES.md#按行采样)如何加上字段名和行号。

四个批量读取函数接受已解码的值，也能读取 Gora 数组。传入非数组返回 `err("expected JSON array")`，空数组返回 `ok([])`。按顺序检查，失败时仅返回首个错误，格式为 `at index N: 原因`，从 0 开始计数。不会返回部分结果或回显输入。对 `[0, 9007199254740993]` 调用 `as_floats`，错误为 `at index 1: inexact integer`。原文档及请求缓存保持不变。参见[批量采样](../EXAMPLES.md#批量采样)。

元素类型已经确认且完全匹配的原生数组可以直接共享快照。转换或重新检查时，HTTP 请求按实际访问的每个元素计入 16 字节，受累计预算限制。静态路由求值按输入长度预留，每个元素计一步和 16 字节，包含提前失败的调用。读取大文件和请求时，先限制原始字节数，必要时再限制数组长度。

语法错误返回 `invalid JSON`，重复键返回 `duplicate JSON key`，第 65 层容器返回 `JSON too deep`。解码预算为 16 MiB，包括字符串和键的 UTF-8 字节、保留的数字原文、每个数组元素 16 字节、每个对象成员 48 字节。编码结果也受 16 MiB 限制。超限返回 `data too large`。读取不可信文件时可先用 `fs.read_limit` 限制原始输入。已有 `data.decode` 仍允许重复键，`req.json` 沿用[原有规则](#路由与响应)。

## 缺键时使用默认值

2.8 的命令行和服务都能用 `get_*_or` 读取可选字段。下例依次输出 `1`、`0` 和 `expected JSON integer`。

```gora
import json "std/json"

main() => {
    json.decode("[{}, {\"quantity\":0}, {\"quantity\":null}]") ? {
        ok(rows) => {
            loop row in rows {
                json.get_int_or(row, "quantity", 1) ? {
                    ok(n) => { print(n) }
                    err(e) => { print(e) }
                }
            }
        }
        err(e) => { print(e) }
    }
}
```

参数表达式从左到右各求值一次，包括默认值表达式。调用先检查对象和字符串键，只有字典里找不到键时才选用默认值。随后按对应的 `as_*` 规则读取选中的值。显式 `null`、类型错误、溢出和精度损失都不会触发回退。要单独接受 `null` 请用 `get` 和 `kind`。

编译期能确定键或默认值类型不匹配时报告 E014。`get_float_or` 允许整数默认值，选用它时必须能精确转成浮点数。例如缺键时传入 `9007199254740993` 会得到 `err("inexact integer")`。运行时才知道类型的默认值只在选用时校验。必填字段继续用 `get_*`。见[库存预检](../EXAMPLES.md#库存预检)。

## 时间、数学与随机数

**2.3 版**。导入 `std/time`、`std/math`、`std/random`。UTC 转换和数学函数可以静态求值。读时钟、休眠和获取随机数在运行时执行，不能用来初始化 HTTP 文件级绑定。服务直接或经导入的模块调用 `time.sleep_ms` 或 `random.bytes` 均报 E044。

| 调用 | 返回值与边界 | 示例 |
| --- | --- | --- |
| `time.unix_ms()` | R(int)，自 1970-01-01 UTC 起的毫秒数，系统校时可使它回退 | `let now = time.unix_ms()?` |
| `time.monotonic_ms()` | R(int)，单调时钟毫秒数，只用于同一进程内计算时间差 | `let start = time.monotonic_ms()?` |
| `time.format_utc(ms)` | R(string)，整数毫秒，公历 0001 至 9999 年。超出报 `timestamp out of range` | `time.format_utc(-1)` 得到 `ok("1969-12-31T23:59:59.999Z")` |
| `time.parse_utc(text)` | R(int)，仅接受 `YYYY-MM-DDTHH:mm:ss.sssZ`，非法日期、闰秒、时区偏移或缺失毫秒报 `invalid UTC timestamp` | `time.parse_utc("1970-01-01T00:00:00.000Z")` 得到 `ok(0)` |
| `time.sleep_ms(ms)` | R(none)，仅 CLI，0 至 60,000 整数毫秒。越界报 `invalid sleep duration` | `time.sleep_ms(25)` |
| `math.abs(x)` | R(T)，T 为 int 或 float。最小整数取绝对值报 `integer overflow` | `math.abs(-5)` |
| `math.min(a,b)`、`math.max(a,b)` | R(T)，同类型数字。正负零相遇时分别取负零、正零 | `math.min(1.5,2.0)` |
| `math.clamp(x,low,high)` | R(T)，同类型数字，将 x 限制在闭区间内。下限大于上限报 `invalid clamp range` | `math.clamp(120,0,100)` 得到 `ok(100)` |
| `math.sqrt(x)` | R(float)，负数报 `negative square root` | `math.sqrt(4.0)` |
| `math.floor(x)`、`math.ceil(x)`、`math.round(x)` | R(float)，依次向下、向上、取最近整数。round 在中点朝远离零的方向取整 | `math.round(-1.5)` 得到 `ok(-2.0)` |
| `math.powi(x,n)` | R(float)，float 底数、int 指数。零次幂为 1.0，负指数先取倒数，再按二进制逐次平方 | `math.powi(2.0,-3)` 得到 `ok(0.125)` |
| `random.below(n)` | R(int)，均匀取 `0 ≤ x < n`，非正整数上界报 `invalid random bound` | `random.below(100)` |
| `random.unit()` | R(float)，用 53 个随机位生成 `0.0 ≤ x < 1.0` | `let x = random.unit()?` |
| `random.hex(n)`、`random.bytes(n)` | R(string) 或 R(字节缓冲区)。请求 1 至 4,096 字节，前者返回 2n 个小写十六进制字符，后者仅 CLI 可用 | `random.hex(8)` 得到 16 个字符 |

示例中的 `?` 用于返回字符串错误的结果函数。时钟读取或休眠失败返回 `clock unavailable` 或 `sleep failed`。数学函数不自动转换整数与浮点数，混合类型比较返回 `different numeric types`。开方、取整只接受 float。乘幂每一步遵循[浮点运算边界](01-language.md)，除零、溢出和非零下溢可通过结果分支处理。

随机源来自操作系统，失败返回 `random source unavailable`。长度越界报 `invalid random length`。每个请求与其任务共享 4,096 个随机字节，超出报 `random budget exceeded`。`unit` 消耗 8 字节，`below` 每次抽取 8 字节，通过拒绝采样消除取模偏差，连续 64 次未命中报 `random retry limit`。被拒绝的抽取也计入预算。

## 结构化日志

**2.3 版**。`import log "std/log"`。每条记录是写入标准错误的一行 JSON，含 `event`、`level` 和 `unix_ms`。事件名必须是 1 至 64 位 ASCII 字母、数字、点、下划线或短横线组成的字符串字面量，否则报 E099。事件名公开可见，不要在源码里写入凭据。

| 调用 | 结果与字段 |
| --- | --- |
| `log.info(event,detail)`、`log.warn(event,detail)`、`log.error(event,detail)` | R(none)。传 `none` 时省略 detail。其他值整体替换成 `"[redacted]"`，不展开对象或错误消息 |
| `log.access(event,status)` | R(none)。仅在请求中可用，附加调用方提供的整数状态码和请求开始至调用时的 `elapsed_ms`。无请求报 `expected HTTP request`，状态码超出 100 至 599 报 `invalid log status` |

CLI 同步写入。服务每个请求含所有任务最多尝试记录 16 条，超出返回 `log budget exceeded`。进程共享 128 条的异步队列。成功表示已入队，写入失败或停机仍可能丢失记录。队列满、线程不可用或已检测到输出失败分别返回 `log queue full`、`log worker unavailable`、`cannot write log`。请求清理完毕后最多再等 100 毫秒排空日志。见[采样服务与日志脱敏](../guides/http.md#采样服务与日志脱敏)。

## 测试断言

2.2 的命令行程序可导入 `import t "std/test"`。断言成功返回 `true`，失败在调用位置报告 T001 并结束当前进程。详见[测试发现和隔离](../guides/projects.md#编写和定位测试)。

| 调用 | 返回值 | 说明 |
| --- | --- | --- |
| `t.assert(condition, message)` | bool | 条件为布尔值，失败输出指定的字符串 |
| `t.equal(actual, expected)` | bool | 采用标量 `==` 规则，失败显示期望值与实际值。类型不兼容或比较容器可能触发 R001 |

## 路由与响应

`GET "/user/:id" (req) => { … }` 把单段路径绑定为字符串 `req.id`。固定路径优先。同一路径可分别接收 GET 和 POST。第一次访问 `req.json` 时按旧规则解析并缓存 UTF-8 JSON 对象。读取缺失字段、无效 JSON 或顶层非对象返回 400，超过 1 MiB 返回 413。

```gora
app 8080 {
    POST "/double/:id" (req) => {
        let n = req.json.n
        let result = chan()
        go {
            result <- n * 2
        }
        let value = <-result
        ret 200 { id: req.id, value: value }
    }
}
```

把程序保存为 `double.gr`，用 `gorac dev double.gr` 启动。另开终端运行 `curl -H 'Content-Type: application/json' -d '{"n":21}' http://127.0.0.1:8080/double/a`，得到 `{"id":"a","value":42}`。把 21 换成字符串会触发动态类型错误。生产接口应在计算前验证输入。

所有路径都要返回。`ret 201 { created: true }` 返回 JSON 对象，也可返回命名记录或 `req.json`。状态码 200 至 599，排除 204、205、304。`static "/assets" => "assets"` 在构建时嵌入资源，`cors "https://example.org"` 声明允许的来源。见[站点示例](../../examples/site.gr)和[部署指南](../guides/http.md#部署到反向代理后)。

## 请求内并发

| 操作 | 语义 | 失败或结束 |
| --- | --- | --- |
| `chan()` | 创建请求内无缓冲通道 | 只用于路由及其子块 |
| `go { … }` | 启动任务，最多 64 个。捕获不可变绑定和路径参数 | 禁止直接读请求体、捕获外部可变绑定、嵌套启动或 `ret` |
| `ch <- x`、`<-ch` | 发送语句与接收表达式配对，等待另一端 | 关闭后单独收发返回 500，等待超时返回 504 |
| `close(ch)`、`loop x in ch { … }` | 发送者关闭后遍历结束，重复关闭无副作用 | 多次发送且使用循环接收时须有明确的关闭方 |

请求处理器启动后的 5 秒期限和客户端取消都会限制等待。任务失败会取消其他等待。发响应前取消剩余任务并等它们退出，需要结果就先接收。不要把 `go` 当成跨请求的后台任务。参见[流式求和](../../examples/channels.gr)。

### 值与内存

运行时为共享的堆值维护引用计数，编译器在值不再需要时释放引用。程序无需手动释放。数组和字典按值观察，写入时可以复用独占存储或复制共享内容。`let saved = xs` 后再改 `xs[0]` 不会改动 saved，发送、迭代与切片同样保留快照。`xs[] = xs` 追加旧值，不形成自身引用。预算按操作与内容计费，共享存储也可能被重复计入。16 MiB 的[请求预算](01-language.md#请求参数与响应)不能当作进程内存上限。

## HTML 模板

| 场景 | 写法 | 约束 |
| --- | --- | --- |
| 内联 HTML | `ret 200 html "<p>{{.name}}</p>", { name: req.name }` | 字段按文本、属性或 URL 上下文转义。字段与占位符须对应，内联只用标量 |
| 命名视图 | `view hello => "<h1>{{.name}}</h1>"`，路由用 `ret 200 view hello, { name: "Ada" }` | 在 app 前声明。也可写 `view hello => file "views/hello.html"` |
| 条件 | `{{if .ready}}可用{{else}}等待{{end}}` | 布尔条件，可省略 else，块嵌套最多 32 层 |
| 列表 | `{{range .names}}<li>{{.}}</li>{{else}}空{{end}}` | 当前项用点，禁止嵌套列表。复杂计算放进路由 |
| 组合 | `view home layout base => file "views/home.html"` | 布局和组件在编译期展开，声明、映射和路径见[站点指南](../guides/site.md) |

只把可信内容作为模板，外部输入作为字段值。HTML 成功响应使用 `text/html; charset=utf-8`。模板语法和静态字段错误在编译时报告，外部模板带文件位置及声明位置。请求处理失败沿用 JSON 错误响应。
