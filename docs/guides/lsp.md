# 在编辑器中使用 Gora

从 2.1.1 起，`gorac lsp` 提供实验性的本地[语言服务协议](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.17/specification/)支持。语言规则和诊断来自当前 SDK 的 Gora 编译器。2.2 以 Gora 实现协议、索引和编辑功能，直接在编译器进程内运行，无需 Python 或 Clang。2.1.1 的适配器需要 Python 3.10+，仅支持全文同步。

## 连接 VS Code

推荐 VS Code 1.99 或更高版本，搭配 Gora 2.9 或更高版本的 SDK 及 [Gora for VS Code v0.9.0](https://github.com/goralang/gora-vscode/releases/tag/v0.9.0)。扩展单独在 GitHub 发布，未上架插件市场，也不包含编译器。

1. 安装 [Gora SDK](llvm.md#系统安装包)，重启终端和 VS Code，运行 `gorac version`。命令找不到时检查 [PATH](llvm.md#设置环境变量)。使用 WSL、SSH 或开发容器时，在工作区所在的环境安装 SDK 和扩展。
2. 下载 [gora-vscode-0.9.0.vsix](https://github.com/goralang/gora-vscode/releases/download/v0.9.0/gora-vscode-0.9.0.vsix) 与插件专用的 [SHA256SUMS](https://github.com/goralang/gora-vscode/releases/download/v0.9.0/SHA256SUMS)。在下载目录用 Linux 的 `sha256sum -c SHA256SUMS` 或 macOS 的 `shasum -a 256 -c SHA256SUMS` 校验。Windows 用 `Get-FileHash .\gora-vscode-0.9.0.vsix -Algorithm SHA256` 比对摘要。SDK 的校验清单与插件同名，请分开存放。

   v0.9.0 的 VSIX 文件 SHA-256 为 `5921fe99a4fec3aaeb8fe7510305df925f1f485501642f105d2d62c03659aae5`。

3. 在扩展视图的“…”菜单选择“从 VSIX 安装”，选中刚校验的文件。也可以在下载目录执行以下命令。

```sh
code --install-extension ./gora-vscode-0.9.0.vsix
```

打开可信文件夹中的 `.gr` 文件。语言状态显示 `Gora: Native LSP` 时，扩展已自动启动 `gorac lsp --stdio`。无需配置 `gora.serverPath`。用下文的[模块示例](#验证和限制)检查诊断和跳转。

### 代码片段

在 `.gr` 文件中输入前缀并选中对应的补全项，按 Tab 切换占位符。也可以执行“插入代码片段”，搜索 `Gora 2.3`、`Gora 2.6`、`Gora 2.7`、`Gora 2.8` 或 `Gora 2.9`。

| 前缀 | 插入位置 | 默认行为 |
| --- | --- | --- |
| `grfn` | 文件顶层 | 定义带参数和返回类型的 `twice`，调用 `twice(21)` 得到 `42` |
| `grloop` | 函数体 | 遍历整数，跳过负数并在遇到零时退出 |
| `grjson` | 文件开头 | 导入 `std/json` 并定义 `readPort`，返回 `result[int, string]` |
| `grbatch` | 文件顶层 | 声明带编号、标签、温度和开关四列的 `Batch` 记录 |
| `grcolumn` | 文件开头 | 导入 `std/json` 并定义 `readColumn`，默认读取 `ids` 整数列 |
| `grrow` | 文件开头 | 定义 `Reading`，将解码后的 JSON 数组读成 `result[[Reading], string]`。修改首个占位符会同步修改类型声明、返回类型和构造调用 |
| `grfield` | 文件开头 | 定义 `readField(row)`，默认调用 `json.get_int(row, "id")`。第三个占位符选择类型，第四个填写字段名 |
| `grloopi` | 函数体 | 插入 `loop i, item in [10, 20]` 和打印语句。前两个占位符分别修改下标名和元素名，第三个填写要遍历的值 |
| `grdefault` | 文件开头 | 定义 `readOr(row, fallback: int)`，默认调用 `json.get_int_or(row, "quantity", fallback)`。第三个占位符在四种标量类型之间切换，第四个填写字段名 |
| `grdict` | 空文件 | 生成完整的计数程序。依次按 Tab 修改字典名、键名、输入数组和计数变量名，关联位置同步更新 |
| `grpair` | 函数体 | 插入 `loop key, value in counts`，按字典插入顺序打印键和值。三个占位符依次修改键名、值名和字典表达式 |

`grdict` 和 `grpair` 需要 Gora 2.9 或更高版本。在空白文件中插入 `grdict`，保留默认值并保存。右键运行，输出依次为 `2`、`A 2` 和 `B 1`。用 `grpair` 替换程序最后的循环，输出保持不变。参见[字典片段和入库汇总](https://github.com/goralang/gora-vscode/blob/v0.9.0/README.md#入库汇总和构造字段提示)。

`grloopi` 和 `grdefault` 需要 Gora 2.8 或更高版本。前者在 `main` 中默认输出 `0 10` 和 `1 20`。后者仅在字段缺失时采用默认值，遇到显式 `null` 会返回错误。参见[循环和默认值示例](https://github.com/goralang/gora-vscode/blob/v0.9.0/README.md#库存预检和局部变量)。

前三个片段需要 Gora 2.3 或更高版本。`grbatch` 和 `grcolumn` 需要 2.6，`grrow` 和 `grfield` 需要 2.7。在 `grcolumn` 的第三个占位符选 `float` 会生成 `result[[float], string]` 和 `json.as_floats`。同样的选择在 `grfield` 会生成 `result[float, string]` 和 `json.get_float`。同一文件中只保留一份 `json` 导入。`grrow` 返回遇到的第一个读取错误。要在错误中显示记录下标和字段名，可参考[按行采样库](../../examples/readings/library.gr)。参见[可运行的片段示例](https://github.com/goralang/gora-vscode/blob/v0.9.0/README.md#记录字段和按行采样)和[工作区符号搜索](#工作区符号搜索)。

### 配置与切换

终端能找到 `gorac`，但扩展找不到时，在 VS Code **用户设置**中填写可执行文件的绝对路径。Linux 通常是 `/usr/bin/gorac`，macOS 是 `/usr/local/bin/gorac`。以下 Windows 示例需替换用户名。类型警告和保存时格式化均可选。

```json
{
  "gora.compilerPath": "C:/Users/用户名/AppData/Local/Programs/Gora/gorac.exe",
  "gora.warnTypes": true,
  "[gora]": {
    "editor.defaultFormatter": "goralang.gora-vscode",
    "editor.formatOnSave": true
  }
}
```

- **自动模式**　`gora.languageServer` 默认为 `auto`，优先使用显式指定的 `gora.serverPath`。从旧配置迁移时，移除 `gora.serverPath` 和 `gora.serverArgs` 即可自动选择原生服务。原地升级 SDK 后，在命令面板执行“Gora: 重启语言服务器”。
- **命令行模式**　设置 `"gora.languageServer": "cli"` 可停用服务。SDK 版本较旧、无法识别或服务启动失败时也会回退到 CLI。用“Gora: 检查”检查已保存的当前文件，或设置 `"gora.entry": "src/main.gr"`，在保存时检查指定入口。Gora 2.5 起，CLI 通过 `gorac check --json` 读取 UTF-16 位置。旧 SDK 继续解析文本诊断。CLI 模式不提供未保存诊断和跳转。
- **其他客户端**　通过标准输入输出启动 `gorac --lang=zh lsp --stdio --warn-types`。`--lang=zh` 和 `--warn-types` 可省略。终端直接执行时等待协议消息属于正常行为。只有 2.1.1 的旧服务需要 Python，可用 `GORA_PYTHON` 指定解释器。

### 运行与测试

在可信工作区中先保存改动。要直接运行一个本地 `.gr` 文件，请在编辑器正文或文件标签页上单击右键，选择“运行 Gora 文件”（Run Gora File）。也可以在资源管理器中右键单击单个文件，或在命令面板中执行“Gora: 运行 Gora 文件”来运行当前文件。

扩展以所选文件的目录为工作目录，执行 `gorac run <文件>`，跳过 `gora.entry` 和项目默认入口。例如，在项目中右键运行 `tools/demo.gr` 时，程序从 `tools` 目录读取相对路径。编辑器右上角的运行按钮和“Gora: 运行”仍按下表的项目规则选择入口。

要给程序传入一个文件，在单个源码文件的右键菜单中点“选择输入文件并运行 Gora…”。选择后运行 `gorac run <源码> -- <输入文件>`，`args()[0]` 收到一个完整路径。请先保存源码和输入文件。取消选择不会启动任务，普通运行也不会带上之前的参数。若路径含有 `${…}`，VS Code 可能替换其中的变量，扩展会提示改名或在终端运行。

选过输入文件后，再次右键同一份源码可点“使用上次的输入文件运行 Gora”（Run Gora File with Last Input）。扩展按源文件的完整路径分别记住选择。复用时读取已保存的内容。取消选择保留原路径，重新加载窗口后需要重选。输入文件已删除时不会启动任务。

要检查或编辑刚才传给程序的内容，右键同一份源码，点“打开上次的输入文件”（Open Last Input File）。已有的未保存修改会保留。要取消关联，切回这份源码，在命令面板执行“Gora: 清除上次的输入文件记录”（Forget Last Input Selection）。两项操作都不会运行程序、自动保存或删除文件。清除记录只影响这份源码，任务和终端历史仍保留。

要从输入文件重跑，保存后在当前输入文件正文右键点“用此输入文件重新运行 Gora”（Rerun Gora with This Input），或使用命令面板。该命令只在打开已关联的输入文件时显示。多份源码共用同一输入时，按文件名和所在目录选择要运行的源码。取消、关联已失效或有未保存的修改时不会启动任务。

试用 Gora 2.9 的[入库汇总](../EXAMPLES.md#入库汇总)时，将 `examples/receiving` 复制到可写目录。右键 `main.gr`，点“选择输入文件并运行 Gora…”，选择 `sample.json`。程序以 1 退出，报告下标 1 有未知字段。打开上次的输入文件，把 `"quanity"` 改成 `"quantity"` 并保存。在 JSON 正文右键点“用此输入文件重新运行 Gora”。5 行全部合格，`issues` 为空，退出码为 0。`groups` 中的 `泵😀`、`B` 和 `A` 合计分别为 5、4、1。再到 `library.gr` 查看[构造字段提示](#构造字段提示)。

使用 Gora 2.8 试跑[库存预检](../EXAMPLES.md#库存预检)时，把 `examples/inventory` 整个目录复制到可写位置。右键 `main.gr`，点“选择输入文件并运行 Gora…”，选 `sample.json`。程序会列出三个问题并以 1 退出。打开上次的输入文件，把第二条记录的 `"quantity": -2, "active": null` 改成 `"quantity": 2`，把第四条记录的 `"label": "D4"` 改成 `"sku": "D4"` 并保存。回到 `main.gr`，复用上次的输入文件，四条记录都应通过，退出码为 0。再到 `library.gr` 试用[局部变量导航](#局部变量)。

使用 Gora 2.7 试跑[按行采样](../EXAMPLES.md#按行采样)时，将 `examples/readings` 整个目录复制到可写位置。右键 `main.gr`，选择同目录的 `sample.json`，应看到编号为 12 和 13 的两条告警。把第二条记录的 `"id": 11` 改为 `"id": "11"` 并保存，复用上次输入会得到 `row 1: id: expected JSON integer`。报错中的记录下标从 0 开始。还原并保存 `sample.json`，再次复用该输入文件即可看到原来的两条告警。用 Gora 2.6 可对 `examples/telemetry/main.gr` 选择[批量采样](../EXAMPLES.md#批量采样)中的 `batch.json`。选择和复用输入文件支持 Gora 2.2 及更高版本。

在命令面板搜索 `Gora` 可找到以下命令。项目命令从当前文件向上查找清单，范围限于当前 VS Code 文件夹。要同时操作多个成员，请打开包含 `gora.work` 的目录。

| 命令 | 行为 |
| --- | --- |
| 运行、启动开发服务器 | 执行 `gorac run` 或 `gorac dev`。优先使用 `gora.entry`，否则使用最近项目的默认入口，没有项目时使用当前文件 |
| 运行文件中的测试 | 在 `*_test.gr` 的编辑器、标签页或资源管理器右键菜单中，运行所选文件的所有用例 |
| 刷新 Gora 测试 | 用 2.5 或更高版本的编译器重新发现工作区内的测试 |
| 测试项目、测试项目并统计覆盖率 | 在最近的 `gora.toml` 所在目录执行 `gorac test` 或 `gorac test --cover`，在任务终端查看结果 |
| 检查工作区、测试工作区 | 在最近的 `gora.work` 所在目录执行 `gorac work check` 或 `gorac work test` |

### 测试视图

在可信目录执行 `gorac init demo`，用 VS Code 打开 `demo` 文件夹，再打开 `tests/main_test.gr`。点击 `test_greeting` 行号旁的运行按钮，结果应为通过。在左侧“测试”视图中对该文件选择“运行测试并显示覆盖率”，打开 `src/lib.gr` 即可看到第 1 行已命中。

还可以用 VS Code 打开 SDK 的 `examples/strict_scores` 文件夹，在[评分测试](../EXAMPLES.md#单独运行评分测试)中单独运行 `test_score`，跳过名字相近的两例。若列表没有更新，在命令面板执行“Gora: 刷新 Gora 测试”。

- **发现**　需要 Gora 2.5 或更高版本。扩展递归查找各工作区文件夹中已保存的 `*_test.gr`，跳过隐藏项、符号链接、`vendor`、`dist` 和 `node_modules`。它调用 `gorac test <文件> --list --json` 解析声明。此时无需 Clang，不执行测试。保存后自动更新，出错的文件可单独修复。
- **运行**　保存项目的改动后再执行。扩展在最近的项目根目录或独立测试文件所在目录启动 `gorac test`。选择部分用例时用 [`--exact` 精确匹配](projects.md#单独运行一个测试)。结果、耗时和覆盖率来自[结构化报告](../spec/02-compiler.md#结构化报告)，测试输出单独显示。多个文件覆盖同一个库时，行和分支按命中并集统计。
- **取消与时限**　点击停止按钮可取消本次运行。`gora.testTimeout` 指定测试视图中每个用例的时限，单位为毫秒。默认值 0 表示不限时。超时后继续运行其他用例。
- **兼容**　若使用 Gora 2.2 至 2.4、把 `gora.testExplorer` 设为 `false`，或选择扫描范围外的测试文件，右键运行测试会改用任务终端。要按命令行的项目发现范围或 `gora.work` 成员清单运行，请选“测试项目”或“测试工作区”。

## 逐层扩大选区

使用 Gora 2.10 或更高版本的语言服务，在 `examples/receiving/ranking.gr` 中找到 `sort.indices_desc(totals)`。把光标放在 `totals` 中间，在命令面板执行“扩大选区”（Expand Selection）。重复执行，先后观察参数、完整调用和所在循环。用“缩小选区”（Shrink Selection）返回。编辑器可能额外提供括号内侧、整行等范围。

`textDocument/selectionRange` 使用当前打开的文档版本。可一次传入最多 128 个位置，返回顺序与请求一致。位置使用 UTF-16 代码单元，不能落在代理对中间。语法有效时最多保留靠近光标的 28 层语法范围、当前词元和整个文档。相同范围只保留一次。尚未输入完整时，服务只使用能确定的词元、行或整个文档。

按模块别名输入 `sort.` 可找到 `asc`、`desc`、`indices`、`indices_desc`。两个下标函数的返回类型都是 `[int]`，在 `loop i, pos in sort.indices_desc(totals)` 中悬停 `i` 和 `pos` 都能看到 `int`。下标如何对应到原记录见[入库排名](../EXAMPLES.md#入库排名)。

## 构造字段提示

使用 Gora 2.9 的语言服务打开[入库汇总库](../../examples/receiving/library.gr)，在 VS Code 中确认编辑器的内嵌提示已启用（`editor.inlayHints.enabled`）。在 `Count(i, 0, 0)` 处可看到 `first:`、`lines:` 和 `quantity:`。这三个标签依次说明原始位置、行数和总量，复制或保存代码不会带上它们。

- 位置构造只在参数个数与记录相符时显示提示。普通函数、已写字段名的构造、与字段同名的单个变量和未完成的调用都会省略相应提示。跨文件使用可见的公开记录，优先读取打开的文件内容。
- 在 `loop sku, total in counts` 中悬停 `sku` 可见 `loop sku: string`。将当前循环的 `sku` 用 F2 改为 `code`，下一行 `Group(code, ...)` 的 `code` 前会出现 `sku:`。撤销即可恢复。对无法判断是字典还是序列的参数，悬停只显示绑定名。
- 客户端可请求 `textDocument/inlayHint`，范围按 UTF-16 编码，含起点、不含终点。仅返回起始位置落在范围内的标签。参数提示类别为 2，右侧留空。负数、倒置范围和切断代理对的坐标返回 `-32602`。CLI 诊断模式不提供内嵌提示。

## 局部变量

使用 Gora 2.8 的语言服务，打开[库存校验库](../../examples/inventory/library.gr)。找到 `loop i, row in doc`，将光标放在 `Issue(i, ... )` 中的 `i` 上。

1. 按 F12 跳到循环头的 `i`。悬停查看下标的 `int` 类型。
2. 按 Shift+F12 查看引用。高亮区分读取和写入。同名的记录字段、字符串、注释和内层重新声明的变量不会混入结果。
3. 按 F2 输入 `sourceIndex` 并确认。应同时更改本次循环的声明和所有引用。可撤销后再试 `row`，该名字已占用，服务会拒绝改名。

支持函数参数、`let` 和 `let~`、循环变量、`ok` 和 `err` 匹配变量及路由请求参数。作用域以当前文件的语法树为准，包括尚未保存的内容。`loop i, rows in rows` 右边仍引用外层的 `rows`。先修复语法错误和重复声明，再用文件中未占用的标识符改名。关键字、内建函数名和 `main` 不可用作新名字。

在 `json.get_int_or(row, "quantity", 1)` 的第三个参数处触发参数提示，可以看到 `fallback`。另外三种读取函数同样支持参数提示，参见[库存预检](../EXAMPLES.md#库存预检)。

## 记录字段

Gora 2.7 的 `gorac lsp --stdio` 提供字段补全、悬停和转到定义。打开[按行采样的库](../../examples/readings/library.gr)，在 `above` 的循环里把光标放在 `row.enabled` 的点后，触发补全。应看到 `id`、`label`、`celsius` 和 `enabled`。悬停在 `celsius` 上能看到 `Reading.celsius: float`。对该字段执行“转到定义”，应定位到 `type Reading` 内的声明。

也可以在有 `report: Report` 参数的函数中输入 `report.alerts[0].`。即使还没有写字段名，服务也会尝试为这次补全临时补齐语法。临时文本不会写回文档或改变诊断。对已经打开的导入模块，使用编辑器中的最新内容。命名构造式里的字段名也可以查看类型和转到声明。

服务从有标注的参数和返回值、构造式、普通 `let`、`?`、结果匹配、数组下标、切片和循环等位置寻找声明。对可变别名、混合数组、动态输入或无法确定的调用会省略字段建议。过长的推导链和其他未完成的语法也可能没有结果。

## 参数提示

在 VS Code 中确认语言状态为 `Gora: Native LSP`，且 `editor.parameterHints.enabled` 已启用。原地升级 SDK 后，执行“Gora: 重启语言服务器”。使用外部服务时，提示能力由该服务决定。

从 2.6 起，`gorac lsp --stdio` 支持 [`textDocument/signatureHelp`](https://github.com/microsoft/language-server-protocol/blob/gh-pages/_specifications/lsp/3.17/language/signatureHelp.md)。客户端在输入 `(` 或 `,` 时可请求提示，在 `)` 后可重新请求外层调用。也可以使用编辑器的“触发参数提示”命令。

在[采样库](../../examples/telemetry/library.gr)的 `above(batch, 80.0)` 中，把光标放在逗号之后。应看到 `above(batch: Batch, threshold: float): result[Alerts, string]`，选中 `threshold: float`。在 `Batch(ids, names, values, flags)` 中，按字段顺序提示四个数组类型。在 `json.as_floats(` 后可看到成功类型为 `[float]` 的结果签名。

服务优先读取已打开模块的内存内容，支持本地函数、按位置构造的记录、导出的声明和标准库。嵌套调用和数组内部的逗号不占用外层参数。字符串或注释内、不可见的私有声明、找不到签名或超出参数个数时不提示。正在键入的调用可以缺少右括号，声明头缺失或源码无法分词时可能无法提示。命令行回退模式不提供这项功能。

## 项目依赖

打开[项目](projects.md)的 `src/main.gr`，在 `import math "pkg/calc"` 对应的 `math.twice` 上试用补全、悬停和跳转。服务与命令行共用 `gora.toml`、`gora.lock` 及校验逻辑，读取本地缓存或 `vendor`。未保存的库编辑优先于磁盘文本。服务不会获取 Git 依赖、改写清单或执行测试。

使用[本地成员引用](projects.md#引用本地成员)时，可以从调用方跳到目标成员的 `src/lib.gr`。目标成员未保存的源码也参与诊断。原生模式会监听工作区中的 `.gr`、`gora.toml`、`gora.lock` 和 `gora.work` 变化。

新增依赖后请在项目根目录执行 `gorac install`。客户端发送 `workspace/didChangeWatchedFiles` 时会重新检查打开的文档。客户端未发送通知时，请保存或重新打开入口。

## 工作区符号搜索

2.3 版收到 `workspace/symbol` 时先查已打开的文档，再从客户端声明的工作区按目录层次查找未打开的 `.gr` 文件。可在 VS Code 用“转到工作区中的符号”搜索库函数。例子是打开包含 `examples` 的文件夹，只打开 `modules.gr`，搜索 `twice` 并跳转到库定义。2.2.1 只搜索已打开的文档。

- 客户端通过 `initialize.workspaceFolders` 指定本地文件夹，未提供或为 `null` 时回退到 `rootUri`。空列表或没有可用根目录时只搜索已打开的文档。支持 `workspace/didChangeWorkspaceFolders`。打开单个文件不会扩大磁盘搜索范围。
- 已打开的文档优先使用内存内容。关闭后，下次搜索会重新读取工作区内的磁盘版本。每次查询重新列目录，按源码内容摘要复用符号，改名、删除、时间戳不变的修改均无需等待文件监视通知。
- 搜索忽略隐藏条目、`vendor`、`node_modules`、`dist`、符号链接和 Windows 重解析点。请只打开可信目录。无法读取、编码无效或解析失败的文件会跳过。不会执行用户程序或下载依赖。
- 每次最多返回 256 项。磁盘查询最多接收 64 个根目录，跳过文件系统根目录，向下最多 32 层。最多排入 1,024 个目录、检查 16,384 个条目、读取 16 MiB 源码，单文件最多 256 KiB。超出范围的文件仍可打开后搜索。
- 搜索期间可发 `$/cancelRequest`，`params.id` 须与原请求的值和类型一致。服务在目录和文件之间检查输入，取消成功仅回一次 `-32800`，不发送部分结果。已完成的请求不会撤回。解析单个文件时不会中断，其他消息按顺序处理，预读队列最多 64 帧、4 MiB。

## 验证和限制

打开 [modules.gr](../../examples/modules.gr)，把光标放在 `twice` 上查看签名并跳到库。把 `21` 换成 `bad`，未保存时应出现 E011。撤销并格式化，确认错误消失。

使用 **2.4 SDK** 时，在示例副本的 `lib/helper.gr` 末尾添加 `pub keep(xs:[int]):[int]=>xs`，将入口中的 `helper.twice(21)` 换成 `helper.keep([1, 2])`。悬停和补全都显示 `keep(xs: [int]): [int]`。先保存这两个文件，再在库里把两处 `[int]` 改为 `[string]`，无需保存就能在入口的 `1` 看到 E096。撤销改动或关闭并放弃库文件的编辑，诊断消失。悬停在 `args()` 或 `split` 上可查看字符串数组返回类型。要查看[跨调用警告](../spec/02-compiler.md#可选类型警告)，启用 `gora.warnTypes`。

插件 v0.9.0 对[带下标的循环](../spec/01-language.md#带下标的循环)区分下标与元素，也为[一维数组标注](../spec/01-language.md#一维数组标注)着色。Gora 2.4 和 2.5 可在参数与普通返回类型中使用 `[int]`、`[string]`。Gora 2.6 还支持 `[float]`、`[bool]`，四种数组均可用于记录字段和 `result` 的成功值。2.7 增加[命名记录数组](../spec/01-language.md#命名记录数组)，如 `[Reading]` 和 `[rows.Reading]`。

| 功能 | 范围 |
| --- | --- |
| 诊断 | 本地 file URI，按 UTF-16 位置增量同步，也接受全文替换。按顺序应用同一批编辑，忽略过期版本和切断代理对的范围。打开、编辑、保存和关闭时检查。按入口报告首个错误，普通检查成功后才可能报告首条警告 |
| 工作区符号 | `workspace/symbol` 按名称做不区分大小写的子串匹配，返回函数、类型和路由的文件 URI 与 UTF-16 范围。查找范围和取消方式见[工作区符号搜索](#工作区符号搜索) |
| 未保存文件 | 打开的源码保留在内存，导入优先用快照。成功检查的入口记录实际依赖，编辑无关文件时复用结果。未打开的依赖、模板和资源从磁盘读取。检查不执行用户程序 |
| 导航 | 函数、类型、导入和常见局部绑定的悬停、定义。按导入别名补全，文档符号包含路由。编辑中的不完整语法可能只有词法补全 |
| 构造字段提示 | 2.9 起在按位置构造的命名记录实参前显示字段名 |
| 扩大选区 | 2.10 起支持 `textDocument/selectionRange`，按当前缓冲区返回每个光标所在的嵌套语法范围 |
| 参数提示 | 2.6 起按 UTF-16 光标位置查找当前调用，显示参数名、已有类型标注和当前参数 |
| 记录字段 | 2.7 起按声明补全字段、显示字段类型并转到定义，支持模块和未保存的源文件 |
| 引用与重命名 | 查找已打开或已加载模块中的函数调用。可重命名私有非 main 函数，2.8 起也能查找和重命名文件内的局部变量。目标须为未占用的标识符。不扫描整个工作区 |
| 格式化 | 复用 `gorac fmt` 的格式化器返回全文编辑，是否写盘由编辑器决定。语法错误时不返回修改 |

同一库被多个入口引用时，重复的诊断只发布一次。编辑会对新版本回报诊断并跳过无变化的其他文档，保存或文件监视通知可强制刷新。服务串行处理消息，单帧上限 16 MiB。打开大量文件时检查可能变慢。每次重新解析已修改的文件。单独打开引用上级目录的库时，需同时打开入口才能确定根目录。尚未提供调试或全工作区重构。遇到模块根目录歧义时，用 [`gorac check`](../spec/02-compiler.md) 检查保存后的入口。
