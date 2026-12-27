# HTTP 请求与响应

[全部示例](../EXAMPLES.md) · [安装与构建](../../README.md)

在本机调试通道时，运行 `./gorac dev examples/channels.gr`，再请求 `http://127.0.0.1:8080/stream`。开发模式只监听本机。

## 部署到反向代理后

1. 用 `gorac build examples/main.gr -o server` 构建。让进程管理器用普通账户运行，设置 `GORA_HTTP_STATS=1`，收集标准错误。正式构建监听所有接口，使用防火墙或隔离网络限制 8080 只允许代理访问。`dev` 仅用于本机开发。
2. 在入口代理终止 TLS。下面是同机 NGINX 的 server 块示例，域名、证书链和私钥路径按部署环境替换。限制私钥读取权限，配置证书续期。按 [HTTPS 配置](https://nginx.org/en/docs/http/configuring_https_servers.html)和[代理参数](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)核对本机版本，执行 `nginx -t` 通过后再加载。
3. 先测后端 `curl -fsS http://127.0.0.1:8080/ping`，再测真实 HTTPS 域名的同一路径。两次都应返回 `{"status":"ok"}`。

```nginx
server {
    listen 443 ssl;
    server_name api.example.org;
    ssl_certificate /etc/nginx/tls/fullchain.pem;
    ssl_certificate_key /etc/nginx/tls/privkey.pem;
    client_max_body_size 1m;
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Connection close;
        proxy_request_buffering on;
        proxy_connect_timeout 2s;
        proxy_read_timeout 30s;
    }
}
```

缓冲请求体可减少慢上传占用后端连接的时间，应同时限制代理的临时文件空间。按业务配置代理超时，观察代理的 4xx、5xx 和耗时分布，再对照[进程统计](#http-服务统计)中的过载与超时。日志避免记录原始路径参数、查询串、凭据和正文，设置轮转、权限与保留期限。

更新时先启动另一端口或实例，健康检查通过后切换上游并摘除旧实例，再向旧进程发送停止通知。管理器的强制终止时间应长于 `GORA_HTTP_SHUTDOWN_MS` 并留出余量。确认最终状态为 `graceful`、退出码为 0 后回收旧实例。若为 `timeout`，排查在途请求与等待期限。单实例复用同端口会有短暂中断。

## 从一条路由到并发请求

下表中的八个示例及[站点示例](site.md)都监听 8080 端口。每次用 `./gorac run examples/main.gr` 的形式启动一个文件，在另一个终端运行 `curl -i http://127.0.0.1:8080/ping`，按表替换文件名和路径。切换前按 Ctrl+C 停止服务。

| 文件 | 练习内容 | GET 路径 | 预期结果 |
| --- | --- | --- | --- |
| [main.gr](../../examples/main.gr) | 返回 JSON | `/ping` | 200，`{"status":"ok"}` |
| [expressions.gr](../../examples/expressions.gr) | 变量与编译期求值 | `/sum` | 200，`{"result":30}` |
| [functions.gr](../../examples/functions.gr) | 函数与分支 | `/score`、`/missing` | 得分 75，等级 `pass`。第二条返回 404 |
| [results.gr](../../examples/results.gr) | 匹配 `ok` 和 `err` | `/user/1`、`/user/2` | 200 返回用户，404 返回访客名 `guest` |
| [requests.gr](../../examples/requests.gr) | 读取路径参数 | `/user/1`、`/user/2` | 同一条动态路由分别返回 200 和 404 |
| [channels.gr](../../examples/channels.gr) | 遍历数组和通道 | `/numbers`、`/stream` | 两次求和分别为 10 和 6 |
| [sampling.gr](../../examples/sampling.gr) | 2.3 版，[采样与日志](#采样服务与日志脱敏) | `/` | 200，`{"ready":true}` |
| [text.gr](../../examples/text.gr) | Unicode 切片与拼接 | `/sample` | `prefix` 为 `你好`，`joined` 为 `two/three/four` |

## 验证 POST 和错误分支

启动 `examples/requests.gr`。下面三次请求只改变 JSON 请求体。

```sh
url=http://127.0.0.1:8080/hello/Gora
curl -i -H 'Content-Type: application/json' -d '{"greeting":"你好"}' "$url"
curl -i -H 'Content-Type: application/json' -d '{}' "$url"
curl -i -H 'Content-Type: application/json' -d '{"greeting":42}' "$url"
```

三次请求依次返回 200、400、500。第一条返回 `{"message":"你好, Gora"}`。第二条读取不到字段。第三条能够读取数字，但数字与字符串拼接时出现运行时类型错误。首次读取 `req.json` 时，单个 JSON 对象连同空白最多为 1 MiB，超限返回 413。

切换到 `examples/channels.gr`，向服务提交一组整数。路由启动请求内任务求和，通过通道取回结果，响应中 `sum` 为 10，`count` 为 3。

```sh
curl -i -H 'Content-Type: application/json' -d '{"numbers":[2,3,5]}' http://127.0.0.1:8080/sum
```

切换到 `examples/text.gr`，传入空白字符串。命名类型 `Token` 的字段 `kind` 为 `empty`，`none` 序列化为 JSON 的 `null`。

```sh
curl -i -H 'Content-Type: application/json' -d '{"text":" "}' http://127.0.0.1:8080/token
```

## 严格读取请求体

**2.4 版**可以在路由中选择 `json.request(req)`。下面的路由接受任何合法 JSON 值，包括数组和 `null`。请求体语法错误、编码错误和重复键由路由处理。

```gora
import json "std/json"

app 8080 {
    POST "/kind" (req) => {
        json.request(req) ? {
            ok(document) => ret 200 { kind: json.kind(document) }
            err(reason) => ret 400 { error: reason }
        }
    }
}
```

- 在路由内读取请求，再将解码结果交给共享函数。命令行可用 `json.decode` 提供同样的数据。任务不能直接读取正文。服务及其依赖仍不能调用 `json.decode` 或 `json.encode`。
- 严格读取把对象解码为字典。用 `json.get(document, "scores")` 区分缺失字段和已有的 `null`。用 `json.as_int` 验证整数，`90.0`、`9e1` 和 `"90"` 都会失败。构造响应时选取需要的字段，直接转发原请求对象仍用 `req.json`。
- 同一请求内，两种接口按需解析同一份原始字节，分别缓存结果，包括严格读取的失败结果。旧接口对重复键取末值，转发时保留数字拼写。严格读取拒绝解码后重名的键，即使旧接口已经读取过正文。
- 首次读取才处理 `100 Continue` 和分块正文。正文累计超过 1 MiB 时直接返回 413，协议错误由 HTTP 层处理。严格解码成功的展开成本只计入一次请求预算。两种方式都使用时，仍需为两份结果预留资源。

[严格批量评分](../EXAMPLES.md#严格批量评分)展示了怎样把校验错误定位到 `scores[1]`。对未经校验的值直接调用有数组标注的函数，若违反函数约束仍会触发 R001 和 HTTP 500。

2.6 的[采样服务](../EXAMPLES.md#批量采样)在 `POST /alerts` 中用 `json.request(req)` 读取四列数据，先检查列长度上限再转换。`json.as_floats` 遇到无法精确转换的整数时，库保留列名和下标，路由选择返回 400。

2.9 的[入库汇总](../EXAMPLES.md#入库汇总)用 `POST /summarize` 接受 JSON 数组。重复货号会合并。单行的未知字段使响应状态为 422，数量省略时采用 1。重复的 JSON 对象键在解析阶段就会被拒绝，返回 400。

2.10 的[入库排名](../EXAMPLES.md#入库排名)单独提供 `POST /rank`，接收 `{"rows":[{"sku":"A"},{"sku":"B"}],"limit":1}` 这类对象。两行都省略了数量，各算一件，因此两者并列第一，响应会保留两行。省略 `limit` 时取 10，显式传 `null` 时返回 400。

2.8 的[库存预检](../EXAMPLES.md#库存预检)区分文档错误和记录错误。`POST /validate` 遇到重复键时返回 400，能够遍历整批但有记录不合格时返回 422。客户端可按 `issues` 中的 `row` 和 `field` 标出所有要修正的输入。`row` 是数组下标，不随 JSON 源文件的换行而变化。

2.7 的[按行采样服务](../EXAMPLES.md#按行采样)接收对象数组，`json.request(req)` 成功后将同一个文档传给库。`json.get_bool(row, "enabled")` 遇到字符串 `"false"` 会返回错误。示例只在错误前添加行号和已知的字段名，避免把原始输入写回响应。

## 采样服务与日志脱敏

使用 2.3 版运行 `./gorac dev examples/sampling.gr`。在另一个终端执行以下命令。示例只用路径中的整数决定采样率，正文用于观察日志脱敏。

```sh
curl -i -H 'Content-Type: application/json' --data '{"token":"demo"}' http://127.0.0.1:8080/sample/100
curl -i -H 'Content-Type: application/json' --data '{}' http://127.0.0.1:8080/sample/invalid
```

第一条返回 200，包含 UTC 时间 `at`、随机标识 `id`、`percent: 100` 和 `sampled: true`。试试 `/sample/-1`，比例会限制到 0，结果为 false。第二条返回 400。如果时钟或随机源不可用，服务返回 503，内部错误留在脱敏边界内。

查看服务端标准错误。`log.info("sample.received", req.json)` 只留下 `"detail":"[redacted]"`，不会输出 token。成功分支用 `log.access("sample.complete", 200)` 记录状态码和调用时的耗时。非法路径只留下固定的 `sample.invalid` 事件和脱敏标记。事件名始终可见，禁止拼入请求数据。

[示例](../../examples/sampling.gr)选择在无法写日志时继续响应。需要处理队列满等错误时，匹配[日志调用的返回值](../spec/03-api.md#结构化日志)，避免在错误分支反复记录同一失败。日志脱敏不覆盖代理、其他进程或 HTTP 响应。

## 连接上限和过载响应

以下行为适用于 2.1 和 2.2 编译器生成的服务。升级工具链不会改变已有二进制的行为。默认同时处理 12 个连接。服务进程启动时读取 `GORA_HTTP_CONNECTIONS`，接受值为 1 至 32 的 ASCII 十进制数字串。留空、带符号、包含空格或超出范围的值会使服务在监听前报 R005，退出码为 1。要恢复默认值，请移除环境变量。

在 Linux 或 macOS 上可以按原有 8 个连接的上限运行服务。

```sh
./gorac build examples/requests.gr -o server
GORA_HTTP_CONNECTIONS=8 ./server
```

在 Windows PowerShell 中设置 `$env:GORA_HTTP_CONNECTIONS = "8"` 后启动程序，用 `Remove-Item Env:GORA_HTTP_CONNECTIONS` 清除设置。开发模式由子进程读取相同的变量。

| 现象 | 含义 | 调用方处理 |
| --- | --- | --- |
| 503，空正文，`Retry-After: 1` | 持续满载或无法启动处理器。运行时尚未执行路由 | 降低并发。可安全重试时至少等 1 秒，错开重试并限制次数 |
| 408 | 服务端读取请求的 10 秒预算耗尽 | 检查上传速度、正文大小与请求是否完整 |
| 504，`channel timeout` | 已经执行路由，请求内通道等待超时 | 排查收发配对及任务取消，保留服务端 R004 诊断 |

名额包含接收请求、执行任务、写响应和清理连接的时间。满载后给首个等候连接约 250 ms 的机会，持续满载时后续请求直接收到过载反馈。有空位后恢复接入。系统监听队列和网络耗时另计，不能把 250 ms 当作客户端超时上界。写入响应头与正文共享 15 秒预算。对端已断开或无法收取数据时，可能只看到连接关闭或响应不完整。

提高上限会增加线程、套接字及请求内存需求。每请求的 64 个任务上限和 16 MiB 累计预算不变。调整前请在目标主机上同时观察尾延迟、503 比例和资源回收。

## 优雅关闭与重启

从 2.1 起，重新编译服务后，可在终端按 Ctrl+C 停服。Linux 和 macOS 也可向服务或 `gorac run`、`gorac dev` 进程发送 `SIGTERM` 或 `SIGINT`。Windows 控制台支持 Ctrl+Break。没有控制台时，启动 `gorac run` 的 HTTP 服务或 `gorac dev` 的监督程序也可以关闭给驱动的标准输入管道。

1. **停止接入**　监听器收到通知后关闭监听套接字。在系统队列中或已连接但还没有处理名额的请求不会执行路由，客户端可能收到 503 或连接关闭。
2. **等待在途请求**　已获得名额的连接可以继续上传、执行路由、完成请求内任务和发送响应。原有读写、通道和资源限制仍然有效。最后一个连接清理完毕后服务退出 0。
3. **到期退出**　从监听器开始关闭时计算一个共享期限，默认 5 秒。重复通知不会续期。到期仍有请求时，服务尝试向标准错误写入 `[R004] resource limit exceeded: HTTP shutdown deadline`，随后退出 1。客户端可能只收到部分响应。服务管理器应给信号传递和进程清理额外留出时间。

通过 `GORA_HTTP_SHUTDOWN_MS` 在启动时设置等待的毫秒数。仅接受 1 至 30000 的 ASCII 十进制数字串。空值、符号、空格或越界值会在监听前触发 R005，退出 1。移除变量可恢复默认值。以下示例在 Linux 或 macOS 上等待旧服务退出，再用相同端口启动。

```sh
./gorac build examples/main.gr -o server
export GORA_HTTP_SHUTDOWN_MS=8000
./server &
pid=$!
curl --retry 5 --retry-connrefused -fsS http://127.0.0.1:8080/ping
kill -TERM "$pid"
wait "$pid" && ./server
```

重启后从另一个终端再次请求 `/ping`，确认响应内容。Windows PowerShell 可用 `$env:GORA_HTTP_SHUTDOWN_MS = "8000"`，前台按 Ctrl+C 后等进程退出再运行 `.\server.exe`。直接强杀进程会跳过收尾。

[开发模式](../spec/02-compiler.md#开发模式)自动处理切换。同端口重建期间会有短暂空窗。生产环境若要求不中断服务，应先让另一实例通过健康检查，再将流量从旧实例移开。

## HTTP 服务统计

从 2.1 起，重新编译的服务可设置 `GORA_HTTP_STATS=1`。不设置或设为 `0` 时关闭，不创建统计线程。其他值在监听前报 R005，退出 1。以下命令在 Linux 或 macOS 上将标准错误写入单独的日志。请放在站点公开目录以外。

```sh
./gorac build examples/main.gr -o server
GORA_HTTP_STATS=1 ./server 2>service.log
```

在另一个终端执行 `curl -fsS http://127.0.0.1:8080/ping`，等一秒再按 Ctrl+C 停服。Windows PowerShell 可先执行 `$env:GORA_HTTP_STATS = "1"`，再运行 `.\\server.exe 2>service.log`。用 `Remove-Item Env:GORA_HTTP_STATS` 清除设置。

每秒左右写一行 JSON，关闭时再尝试写一次最终快照。标准错误还包含普通诊断。只解析完整且 `event` 等于 `gora.http` 的 JSON 行。以下是一次正常关闭的示例。

```json
{"event":"gora.http","state":"graceful","pid":1234,"uptime_ms":2300,"limit":12,"active":0,"peak":1,"admitted":1,"completed":1,"overload_rejected":0,"start_failures":0,"shutdown_rejected":0,"read_timeouts":0,"write_timeouts":0,"request_timeouts":0,"drain_active":0,"drain_ms":0}
```

| 字段 | 口径 |
| --- | --- |
| `pid`、`uptime_ms` | 服务进程号、从启动统计到采样的毫秒数。重启和开发模式替换进程都会重置统计 |
| `limit`、`active`、`peak` | 名额上限、当前已占用名额、进程内峰值。排队连接不占名额 |
| `admitted`、`completed` | 累计取得名额、处理并清理完毕的连接。完成包含错误响应和客户端断开 |
| `overload_rejected` | 满载等待预算耗尽而拒绝的连接数。按服务端决定计数，不能据此确认对端收到了 503 |
| `start_failures` | 已取得名额，因请求分配、初始化锁或启动工作线程失败而归还的次数 |
| `shutdown_rejected` | 关闭时已接受但尚未取得名额的连接数，不含内核队列中的连接 |
| `read_timeouts`、`write_timeouts` | 读取请求超时次数、向已接入连接写入响应超时次数。两项可以发生在同一连接上 |
| `request_timeouts` | 请求内并发执行期限耗尽次数，包括通道等待。应用主动返回 408、503 或 504 不会增加上述超时或过载计数 |
| `state` | `running` 运行中，`draining` 正在收尾，`graceful` 正常关闭，`timeout` 关闭超时。收尾很快时可能直接看到最终状态 |
| `drain_active`、`drain_ms` | 开始关闭时的活动连接数和已收尾的毫秒数。关闭超时时 `active` 是仍未释放的名额数 |

同一快照满足 `admitted = active + completed + start_failures`。计算每秒接入量时，取同一进程相邻两次 `admitted` 的差值除以时间差。按进程的最后状态统计关闭结果，缺少最终快照时应另查进程退出状态。强杀、标准错误拥堵或写入失败都可能使记录缺失。

统计不增加 HTTP 路由，不采集客户端地址、路径、查询参数、请求头、正文、响应内容或源码位置。字段与数值范围固定，普通诊断和应用日志仍可能带有源码位置或业务数据。限制日志读取权限，转发时仅提取需要的统计字段。
