# HTTP 请求与响应

[全部示例](../EXAMPLES.md) · [安装与构建](../../README.md)

v1.3.0 正式包请用默认 Go 后端。当前源码还支持 [C++17 后端](native.md#原生-http-服务)。[LLVM 原型](llvm.md)尚不支持 HTTP。试用原生通道时，运行 `./bin/gorac --backend=native run examples/channels.gr`。

## 从一条路由到并发请求

下表中的七个示例及[站点示例](site.md)都监听 8080 端口。每次用 `./gorac run examples/main.gr` 的形式启动一个文件，在另一个终端运行 `curl -i http://127.0.0.1:8080/ping`，按表替换文件名和路径。切换前按 Ctrl+C 停止服务。

| 文件 | 练习内容 | GET 路径 | 预期结果 |
| --- | --- | --- | --- |
| [main.gr](../../examples/main.gr) | 返回 JSON | `/ping` | 200，`{"status":"ok"}` |
| [expressions.gr](../../examples/expressions.gr) | 变量与编译期求值 | `/sum` | 200，`{"result":30}` |
| [functions.gr](../../examples/functions.gr) | 函数与分支 | `/score`、`/missing` | 得分 75，等级 `pass`。第二条返回 404 |
| [results.gr](../../examples/results.gr) | 匹配 `ok` 和 `err` | `/user/1`、`/user/2` | 200 返回用户，404 返回访客名 `guest` |
| [requests.gr](../../examples/requests.gr) | 读取路径参数 | `/user/1`、`/user/2` | 同一条动态路由分别返回 200 和 404 |
| [channels.gr](../../examples/channels.gr) | 遍历数组和通道 | `/numbers`、`/stream` | 两次求和分别为 10 和 6 |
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
