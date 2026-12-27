# 运行示例

以下指南以独立包解压目录为工作目录，使用 POSIX shell。先运行 `./gorac version` 核对平台。在源码仓库运行 `sh toolchain/build.sh`（Windows 用 `.\toolchain\build.ps1`） 后，将 `./gorac` 换成 `./dist/sdk/gorac`。Windows 使用 Developer PowerShell 和 `.\gorac.exe`。

## 选择执行方式

| 目标 | 命令 | 预期 |
| --- | --- | --- |
| 直接运行 | `./gorac run examples/words.gr` | 依次输出 `中😀 7` 和 `empty 0` |
| 保留程序 | `./gorac build examples/modules.gr -o modules` | 执行 `./modules` 输出 `42` |
| 调试页面 | `./gorac dev examples/site.gr` | 浏览器访问 `http://127.0.0.1:8080/` |

## 按任务选例子

| 指南 | 可以验证什么 |
| --- | --- |
| [入库排名](#入库排名) | 2.10 版。按总量排名，保留截止名次上的全部并列货号 |
| [入库汇总](#入库汇总) | 2.9 版。按首次接受的顺序合并相同货号，保留行号并找出错误字段 |
| [库存预检](#库存预检) | 2.8 版。为缺失字段补默认值，一次列出所有有问题的行和字段，保留合格记录的原始下标 |
| [按行采样](#按行采样) | 2.7 版。读取对象数组，用同一份输入验证命令行和服务，按行号和字段名定位错误 |
| [批量采样](#批量采样) | 2.6 版。读取四列 JSON 数据，按字段和下标定位错误，筛选高温记录 |
| [单独运行评分测试](#单独运行评分测试) | 2.5 版。发现、精确选择、行和分支覆盖率 |
| [严格批量评分](#严格批量评分) | 2.4 版。CLI 与 HTTP 共用校验，区分字段缺失、空值、重复键和非法元素 |
| [批量评分](#批量评分) | 同一套校验和求和规则，分别处理 JSON 文件和 HTTP 请求，观察 2.3 的解码差异 |
| [采样服务与日志脱敏](guides/http.md#采样服务与日志脱敏) | 2.3 版。用时间、随机数与数学函数处理请求，用固定事件名记录状态与耗时 |
| [检查端口配置](guides/cli.md#检查端口配置) | 文本配置、错误传播。2.3 版可用 [`--json`](guides/cli.md#读取-json-配置) 验证环境变量、限量读取与字段类型 |
| [命令行与文件](guides/cli.md) | 构造记录、定位 UTF-8 错误、传递参数与复制文件 |
| [本地模块与容器](guides/modules.md) | 转发结果、创建字典、遍历声明树和生成索引 |
| [HTTP 请求与响应](guides/http.md) | 路由、JSON、状态码、错误分支与并发求和 |
| [站点与热重载](guides/site.md) | 页面、布局、组件、静态资源和跨域请求 |
| [源码工具与格式化](guides/tools.md) | 运行 gorafmt、还原词法单元和检查码点位置 |
| [前端](guides/frontend.md) | 查看词法单元、语法树和首个诊断 |
| [编译器自举](guides/llvm.md#自举编译器) | 检查多文件程序、生成目标代码与连续重建 |

服务示例使用 8080 端口。`dev` 只监听本机，`run` 默认监听所有网络接口。切换示例前按 Ctrl+C 停止。

## 入库排名

仓库想查看入库数量最多的两个名次。B 和 A 都是 5 件，应当同时列为第二名。Gora 2.10 的[排名库](../examples/receiving/ranking.gr)先调用[入库汇总](#入库汇总)，再把各组的 `quantity` 交给 [`sort.indices_desc`](spec/03-api.md#稳定排序)。按返回的原下标读取组记录，货号、数量和首次入库行就能一一对应。

在 SDK 目录运行[命令行程序](../examples/receiving/rank.gr)。

```sh
./gorac run examples/receiving/rank.gr -- examples/receiving/rank-valid.json
./gorac run examples/receiving/rank.gr -- examples/receiving/rank.json
```

[第一份输入](../examples/receiving/rank-valid.json)的 6 行都有效。C 有 8 件，泵😀 两行合计 7 件，排在第二。[第二份输入](../examples/receiving/rank.json)把 C 的数量改成了 `-1`。程序输出下面的报告并以 1 退出。这里为便于阅读加了换行。

```json
{
  "accepted": 5,
  "distinct": 4,
  "issues": [{"field": "quantity", "reason": "negative quantity", "row": 4}],
  "leaders": [
    {"first": 0, "lines": 2, "quantity": 7, "rank": 1, "sku": "泵😀"},
    {"first": 1, "lines": 1, "quantity": 5, "rank": 2, "sku": "B"},
    {"first": 2, "lines": 1, "quantity": 5, "rank": 2, "sku": "A"}
  ],
  "limit": 2,
  "received": 6
}
```

- `rows` 必填，最多 1,024 行。顶层只接受 `rows` 和可选的 `limit`。省略 `limit` 时取 10，显式传入时须为 1 到 1,024 的整数。`null`、`2.0` 和字符串 `"2"` 都会报错。
- `first` 与 `row` 是从 0 开始的输入行号。`rank` 从 1 开始，等于总量更大的货号数加一。相同总量按首次有效行排序。把第二份输入的 `limit` 改成 3，结果仍为三项。改成 4 时才会看到只有一件的 D。
- `distinct` 统计全部有效货号，`leaders` 只列出名次不超过 `limit` 的货号。无效行不参与排名，`issues` 按输入顺序保留所有被拒行的首个问题。

也可以在 SDK 根目录单独启动[排名服务](../examples/receiving/rank_server.gr)。它和入库汇总示例都监听 8080，切换前请先停止另一项服务。

```sh
./gorac run examples/receiving/rank_server.gr
```

在另一个终端进入同一目录，依次运行两条命令。预期分别得到 200 和 422。

```sh
curl -i -H 'Content-Type: application/json' --data-binary @examples/receiving/rank-valid.json http://127.0.0.1:8080/rank
curl -i -H 'Content-Type: application/json' --data-binary @examples/receiving/rank.json http://127.0.0.1:8080/rank
```

| 结果 | CLI 退出码 | HTTP 状态 |
| --- | ---: | ---: |
| 所有行均有效，含空批次 | 0 | 200 |
| 至少一行无效，返回其余行的排名 | 1 | 422 |
| JSON 或顶层字段错误，或行数超限 | 1 | 400 |
| 文件或请求体超过 1 MiB | 1 | 413 |

CLI 参数个数错误时以 2 退出。一起运行[汇总测试](../examples/receiving/library_test.gr)与[排名测试](../examples/receiving/rank_test.gr)，应通过 22 个测试，覆盖库的 68 行和 56 个分支方向。

```sh
cd examples/receiving
../../gorac test --cover --cover-min 100 --branch-min 100 --json
```

## 入库汇总

仓库收到多行明细。同一个货号可能重复出现，要按首次有效入库的顺序给出总量。Gora 2.9 的[命令行](../examples/receiving/main.gr)和[服务](../examples/receiving/server.gr)共用[汇总库](../examples/receiving/library.gr)。运行示例只读取数据并生成报告。

```sh
./gorac run examples/receiving/main.gr -- examples/receiving/valid.json
./gorac run examples/receiving/main.gr -- examples/receiving/sample.json
```

两份文件只有一个字段名不同。[第一份](../examples/receiving/valid.json)的 5 行全部计入，分组顺序为 `泵😀`、`B`、`A`，数量分别为 5、4、1。程序以 0 退出。[第二份](../examples/receiving/sample.json)把第二行的 `quantity` 拼成了 `quanity`。该行被拒绝，程序输出报告后以 1 退出。

```json
{
  "accepted": 4,
  "distinct": 3,
  "groups": [
    {"first": 0, "lines": 2, "quantity": 5, "sku": "泵😀"},
    {"first": 2, "lines": 1, "quantity": 1, "sku": "A"},
    {"first": 4, "lines": 1, "quantity": 0, "sku": "B"}
  ],
  "issues": [{"field": "quanity", "reason": "unexpected field", "row": 1}],
  "received": 5
}
```

`first` 和 `row` 从 0 开始。`lines` 只统计计入总量的行。第二份输入中的 `B` 到下标 4 才首次通过校验，所以排在 `A` 后面。每次请求都从空字典开始，`distinct` 等于 `len(counts)`。

1. 每行须为对象，只接受 `sku` 和 `quantity`。先按写入顺序[遍历键值对](spec/01-language.md#遍历字典)，遇到未知字段就报告第一个，避免把拼写错误当作省略。
2. `sku` 必须是非空字符串，保留大小写和空格。`quantity` 用 `json.get_int_or` 读取，缺失按 1，保留 0，拒绝负数、浮点数和 `null`。
3. 用 [`dict.get_or`](spec/03-api.md#字典的缺键与空值) 取得累计记录。总数超过 9,223,372,036,854,775,807 时拒绝本行，保留原总量，继续检查后续行。每个无效行只报告一处问题。
4. 按首次有效出现的顺序把记录写入 `groups`。`received` 等于 `accepted` 加上 `issues` 的长度。

运行[库测试](../examples/receiving/library_test.gr)，再启动服务。

```sh
./gorac test examples/receiving/library_test.gr --cover --cover-min 100 --branch-min 100
./gorac dev examples/receiving/server.gr
```

在另一个终端的同一目录执行请求。将 `sample.json` 换为 `valid.json` 可对照修正后的报告。

```sh
curl -i -H 'Content-Type: application/json' --data-binary @examples/receiving/sample.json http://127.0.0.1:8080/summarize
```

| 输入 | CLI 退出码 | HTTP 状态 | 结果 |
| --- | --- | --- | --- |
| 全部有效或空数组 | 0 | 200 | 分组结果，`issues` 为空 |
| 有无效行 | 1 | 422 | 有效行的汇总及错误行号 |
| JSON 无效、对象内有重复键、顶层不是数组或超过 1,024 行 | 1 | 400 | 仅返回 `error` |
| 文件或请求体超过 1 MiB | 1 | 413 | 命令行报告 `file too large`，服务报告 `request body too large` |

CLI 恰好需要一个文件名，参数个数错误时以 2 退出。也可以在编辑器里查看[构造字段提示](guides/lsp.md#构造字段提示)。

## 库存预检

导入前先检查一批商品。这个示例只生成报告，不会写入库存。[命令行](../examples/inventory/main.gr)和[服务](../examples/inventory/server.gr)共用[校验库](../examples/inventory/library.gr)。需要 Gora 2.8 或更高版本。

```sh
./gorac run examples/inventory/main.gr -- examples/inventory/valid.json
./gorac run examples/inventory/main.gr -- examples/inventory/sample.json
```

第一份文件有四条合格记录，`issues` 为空，退出码为 0。第二份[输入](../examples/inventory/sample.json)故意保留三处问题。程序打印报告后以 1 退出。`received` 为 4，`valid` 中是原下标为 0 和 2 的两条记录，`issues` 如下。

| row | field | reason |
| --- | --- | --- |
| 1 | quantity | negative quantity |
| 1 | active | expected JSON boolean |
| 3 | sku | missing JSON field |

`row` 从 0 开始，指向输入数组中的位置。`loop i, row in doc` 使跳过不合格记录后的位置仍然准确。每行必须是对象，否则只记一条 `field` 为 `"$"` 的问题。对象必须有非空字符串 `sku`。省略 `label` 时沿用 `sku`，省略 `quantity`、`kg`、`active` 时分别使用 `1`、`0.0`、`true`。数量须为非负整数，重量须为非负数。已有的空标签、零和 `false` 会保留，`null` 会被报告为错误。参见[缺键时使用默认值](spec/03-api.md#缺键时使用默认值)。

先运行[库测试](../examples/inventory/library_test.gr)，再启动服务。

```sh
./gorac test examples/inventory/library_test.gr --cover --cover-min 100 --branch-min 100
./gorac dev examples/inventory/server.gr
```

在另一个终端的同一目录运行下列命令。把 `sample.json` 换成 `valid.json`，比较两份报告。

```sh
curl -i -H 'Content-Type: application/json' --data-binary @examples/inventory/sample.json http://127.0.0.1:8080/validate
```

| 输入 | 命令行退出码 | HTTP 状态 | 返回内容 |
| --- | --- | --- | --- |
| 全部合格，包括空数组 | 0 | 200 | 完整报告 |
| 有问题的行或字段 | 1 | 422 | 完整报告，可一次修正多处输入 |
| JSON 无效、重复键、顶层不是数组或超过 1,024 行 | 1 | 400 | `error`，不返回部分报告 |

文件和请求体都限制在 1 MiB。超过请求上限时服务会在进入路由前返回 413。命令行只接受一个文件名，参数数量不对时退出码为 2。

## 按行采样

在 SDK 根目录试用[示例文件](../examples/readings/sample.json)。[命令行入口](../examples/readings/main.gr)和 [HTTP 服务](../examples/readings/server.gr)都调用[采样库](../examples/readings/library.gr)。库按顺序读取每个对象的 `id`、`label`、`celsius` 和 `enabled`，构造 `Reading`。只有所有行通过检查，才会从 `[Reading]` 里选出启用且温度至少为 80 °C 的行。

```sh
./gorac run examples/readings/main.gr -- examples/readings/sample.json
./gorac test examples/readings/library_test.gr --cover --cover-min 100 --branch-min 100
./gorac dev examples/readings/server.gr
```

输出中 `received` 为 4，`alerts` 依次包含 12 和 13 两条记录。7 个[库测试](../examples/readings/library_test.gr)覆盖 27 行和 28 个分支方向。启动服务后，在同一目录另开终端。

```sh
curl -i -H 'Content-Type: application/json' --data-binary @examples/readings/sample.json http://127.0.0.1:8080/alerts
curl -i -H 'Content-Type: application/json' -d '[{"id":1,"label":"A","celsius":72,"enabled":false},{"id":"2"}]' http://127.0.0.1:8080/alerts
```

第一份响应返回 200，正文与命令行输出一致。第二份返回 400 和 `{"error":"row 1: id: expected JSON integer"}`。行号从 0 开始。停用的行也要符合字段要求。遇到错误时命令行输出相同的错误对象，退出码为 1。输入上限为 1 MiB、4,096 行，可以提交空数组。超出字节限制时命令行报告 `file too large`，服务返回 413。按 Ctrl+C 停止服务。

## 批量采样

[采样库](../examples/telemetry/library.gr)接收四个等长数组。相同下标代表同一条记录。`ids` 为整数，`labels` 为字符串，`celsius` 用 [`json.as_floats`](spec/03-api.md#严格-json) 读取温度，`enabled` 决定这行是否参与筛选。保留启用且温度至少为 80 °C 的行，顺序不变。每列最多 4,096 项，允许空批次。

在 SDK 根目录创建 `batch.json`，运行[命令行入口](../examples/telemetry/main.gr)，再执行[库测试](../examples/telemetry/library_test.gr)。

```sh
printf '%s\n' '{"ids":[1,2,3],"labels":["A","B","C"],"celsius":[79.5,95,80],"enabled":[true,false,true]}' > batch.json
./gorac run examples/telemetry/main.gr -- batch.json
./gorac test examples/telemetry/library_test.gr --cover --cover-min 100 --branch-min 100
```

输出 `{"celsius":[80.0],"ids":[3],"labels":["C"]}`。B 的温度最高，但已停用。7 个测试应全部通过，覆盖 41 行和 42 个分支方向。

另开两个终端，在第一个终端运行 `./gorac dev examples/telemetry/server.gr`。在第二个终端向[本机服务](../examples/telemetry/server.gr)发送相同文件和一份错误输入。

```sh
curl -i -H 'Content-Type: application/json' --data-binary @batch.json http://127.0.0.1:8080/alerts
curl -i -H 'Content-Type: application/json' -d '{"ids":[1,"2"]}' http://127.0.0.1:8080/alerts
```

第一个请求返回 200，正文与命令行结果相同。第二个返回 400 和 `{"error":"ids: at index 1: expected JSON integer"}`。下标从 0 开始。把同一错误输入交给命令行时，输出相同的 JSON，退出码为 1。文件或正文超过 1 MiB 时，命令行报告 `file too large`，HTTP 返回 413。按 Ctrl+C 停止服务。

## 单独运行评分测试

在 SDK 根目录用 2.5 或更高版本运行[评分库测试](../examples/strict_scores/library_test.gr)。它们直接导入 CLI 与 HTTP 服务共用的校验库。

```sh
./gorac test examples/strict_scores/library_test.gr --list
./gorac test examples/strict_scores/library_test.gr --exact test_score
./gorac test examples/strict_scores/library_test.gr --cover --cover-min 100 --branch-min 100
```

第一条列出 5 个用例。第二条只运行 `test_score`，不会选中 `test_score_empty` 或 `test_score_invalid`。最后一条运行全部用例，库的 20 行和 16 个分支方向全部命中。将最后一条加上 `--json` 可查看[逐点结果](spec/02-compiler.md#测试和覆盖率)。

## 严格批量评分

**服务需要 2.4 SDK，命令行入口也可用 2.3 SDK。** [命令行](../examples/strict_scores/main.gr)用 `json.decode` 读取文件，[服务](../examples/strict_scores/server.gr)用 [`json.request`](guides/http.md#严格读取请求体) 读取请求。两端将解码结果交给[同一个校验函数](../examples/strict_scores/library.gr)。每项须为 0 至 100 的整数，空数组总分为 0。

```sh
printf '%s' '{"scores":[80,90,100]}' > scores.json
./gorac run examples/strict_scores/main.gr -- scores.json
./gorac dev examples/strict_scores/server.gr
```

另开终端测试服务。第一条返回 200 和 `{"sum":270}`。第二条返回 400 和 `{"error":"expected integer","field":"scores[1]"}`。第三条返回 400 和 `{"error":"duplicate JSON key","field":"$"}`，因为转义后的键同名。

```sh
url=http://127.0.0.1:8080/scores
curl -i -H 'Content-Type: application/json' --data-binary @scores.json "$url"
curl -i -H 'Content-Type: application/json' --data-binary '{"scores":[80,90.0,100]}' "$url"
curl -i -H 'Content-Type: application/json' --data-binary '{"scores":[1],"sc\u006fres":[2]}' "$url"
```

错误的 `field` 指出文档根 `$`、字段 `scores` 或从 0 开始的元素位置。缺少字段、字段为 `null`、字段值不是数组时，原因分别为 `missing field`、`null field`、`expected array`。输入上限为 1 MiB，超限文件报 `file too large`，超限请求返回 413。CLI 成功退出 0，读取或校验失败退出 1，参数数量不对退出 2。按 Ctrl+C 停止服务。

## 批量评分

本例随 2.4 SDK 提供，可用 2.3.0 正式 SDK 编译。若旧版解压目录中没有 `examples/scores`，请在包含本例的源码仓库根目录操作，将下面的 `./gorac` 换成 SDK 可执行文件的绝对路径。

在同一目录准备 [main.gr](../examples/scores/main.gr)、[server.gr](../examples/scores/server.gr) 和 [library.gr](../examples/scores/library.gr)。成绩应是 0 到 100 的整数，空数组合计为 0。输入文件和请求体均限制为 1 MiB。先从文件读取，再启动仅供本机调试的服务。

```sh
printf '%s' '{"scores":[80,90,100]}' > scores.json
./gorac run examples/scores/main.gr -- scores.json
./gorac dev examples/scores/server.gr
```

在另一个终端提交相同的数据，再把第二个整数改成字符串。

```sh
curl -i -H 'Content-Type: application/json' --data-binary @scores.json http://127.0.0.1:8080/scores
curl -i -H 'Content-Type: application/json' --data-binary '{"scores":[80,"90",100]}' http://127.0.0.1:8080/scores
```

第一条请求返回 200 和 `{"sum":270}`，与命令行结果一致。第二条返回 400 和 `{"error":"expected integer","field":"scores[1]"}`，下标从 0 开始。将同样的错误数据交给命令行会输出同样的 JSON 并退出 1。缺少文件参数或传入多个路径时退出 2。按 Ctrl+C 停止服务。

**2.3 的限制**　命令行使用[严格 JSON](spec/03-api.md#严格-json)。服务仍用[旧版请求字段读取](spec/01-language.md#请求参数与响应)，缺失和空值无法区分，重复键只保留末值。非数组输入可能返回 500，空字符串会得到总分 0。此例用于本地对照，请勿直接用于接收外部数据。
