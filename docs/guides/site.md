# 站点与热重载

[全部示例](../EXAMPLES.md) · [安装与构建](../../README.md)

v1.4.0 开发版可用 `./bin/gorac --backend=native build examples/site.gr -o site-native` 生成独立站点。运行 `./site-native` 后会监听所有网络接口的 8080 端口。布局、组件、页面和公开资源都已嵌入，更新文件后需要重建。自动重启仍使用 Go 后端。

## 保存并自动重启

从仓库根目录执行下面的命令。若使用已解压的发布包，直接运行 `./gorac --lang=zh dev examples/site.gr`。

```sh
go build -o bin/gorac ./cmd/gorac
./bin/gorac --lang=zh dev examples/site.gr
```

1. 看到 `serving` 后，打开[首页](http://127.0.0.1:8080/)和[文章列表](http://127.0.0.1:8080/articles)。开发模式只绑定本机 IPv4 地址。
2. 在 [nav.html](../../examples/views/components/nav.html) 中将“文章”改为“站点文章”并保存。等终端出现新的进程号，再刷新两页。修改 [site.css](../../examples/assets/site.css) 也会触发重建。
3. 试着把 [greeting.html](../../examples/views/greeting.html) 的 `{{.name}}` 改成 `{{.missing}}`。此时终端应报告 E047，原服务仍能响应。还原该占位符并保存后，新进程会自动启动。
4. 还原示例文件，按 Ctrl+C 停止服务。监听范围和端口冲突处理见[编译器手册](../spec/02-compiler.md)。

## 在同一个服务提供 HTML、静态资源和 JSON

当前 [site.gr](../../examples/site.gr) 需要 v0.4.0 或更高版本。停止其他服务后，从仓库根目录运行 `go run ./cmd/gorac run examples/site.gr`。在发布包解压目录运行 `./gorac run examples/site.gr`。v0.3.0 包内的旧示例使用[字符串视图](https://github.com/goralang/Gora/blob/v0.3.0/examples/site.gr)。

`site.gr` 声明了 `view greeting layout base => file "views/greeting.html"`。编辑 [greeting.html](../../examples/views/greeting.html) 中的标题即可同时修改两条路由。不要将模板放进公开的 `assets` 目录。访问 `/views/greeting.html` 会返回 404。

首页传入固定的 `"Gora"`，问候页传入 `req.name`，两条路由都引用文件顶部的 `greeting`。可先比较 `/` 和 `/hello/Gora` 的响应正文，再试带特殊字符的名字。

```sh
curl -i http://127.0.0.1:8080/
curl -i 'http://127.0.0.1:8080/hello/%3Cb%3E%26'
curl -i http://127.0.0.1:8080/api/ping
```

前两个响应的类型均为 `text/html; charset=utf-8`。首页显示“你好，Gora”。第二个请求把 `<b>&` 作为名字传入，页面包含 `<h1>你好，&lt;b&gt;&amp;</h1>`，浏览器会显示名字中的尖括号。第三个响应仍为 JSON，内容是 `{"status":"ok"}`。

### 验证布局和组件复用

站点的[共享布局](../../examples/views/layouts/base.html)使用 `{{content}}` 放入正文，前后分别引用[导航](../../examples/views/components/nav.html)和[页脚](../../examples/views/components/footer.html)。[列表模板](../../examples/views/articles.html)两次引用[卡片组件](../../examples/views/components/card.html)，分别传入两组标题和路径字段。两篇文章复用同一个[详情模板](../../examples/views/article.html)。

```sh
curl -i http://127.0.0.1:8080/articles
curl -i http://127.0.0.1:8080/articles/layouts
curl -i http://127.0.0.1:8080/articles/components
curl -i http://127.0.0.1:8080/articles/missing
```

前三个请求返回 200，最后一个返回带导航和页脚的 404 页面。将 `nav.html` 中的“文章”改成“站点文章”，使用 `dev` 时等待自动重启，使用 `run` 时停止并重新运行服务。确认首页与以上四个页面的导航同步更新。

### 预览文章的标签列表

[文章模板](../../examples/views/article.html) 根据 `showTags` 决定是否显示标签区。`range` 将每个标签传给 `tag` 组件，空列表使用 `else` 提示。运行示例站点后，向 `/preview` 发送以下请求即可预览 HTML，服务不会保存文章。

```sh
curl -i -H 'Content-Type: application/json' \
  -d '{"title":"第一篇文章","body":"正文","showTags":true,"tags":["Gora","A&B"]}' \
  http://127.0.0.1:8080/preview
```

| 修改请求字段 | 预期响应 |
| --- | --- |
| 按原样发送 | 200，正文包含 `<li>Gora</li><li>A&amp;B</li>` |
| `"tags":[]` | 200，标签区显示“暂无标签” |
| `"showTags":false` | 200，正文中没有标签区。仍需提供 `tags` 字段 |
| `"showTags":"false"` | 500，字符串不能作为模板布尔条件 |
| `"tags":[{"name":"Gora"}]` | 400，逐字段读取 JSON 数组只接受支持的标量 |

### 静态资源与独立部署

首页和问候页都通过 `/assets/site.css` 加载[样式表](../../examples/assets/site.css)。`static "/assets" => "assets"` 左边是 URL 前缀，右边是相对于 `site.gr` 的目录。下面三次请求应分别返回 200 和 CSS 正文、200 和响应头、404。

```sh
curl -i http://127.0.0.1:8080/assets/site.css
curl -I http://127.0.0.1:8080/assets/site.css
curl -i http://127.0.0.1:8080/assets/missing.css
```

在源码仓库运行 `go run ./cmd/gorac build examples/site.gr -o bin/site` 后，可以将 `bin/site` 单独复制到其他目录运行。修改 HTML 或 CSS 后重新构建，使用 `gorac run` 时停止并重新运行即可。

## 验证跨域 JSON 请求

保持 [site.gr](../../examples/site.gr) 运行。示例允许 `http://localhost:5173`。先模拟浏览器在发送 JSON 前的预检，再验证实际请求。

```sh
url=http://127.0.0.1:8080/api/echo
curl -i -X OPTIONS "$url" \
  -H 'Origin: http://localhost:5173' \
  -H 'Access-Control-Request-Method: POST' \
  -H 'Access-Control-Request-Headers: content-type'

curl -i "$url" \
  -H 'Origin: http://localhost:5173' \
  -H 'Content-Type: application/json' \
  -d '{"name":"Gora"}'
```

第一次返回 204，允许的方法是 POST，允许的请求头是 Content-Type。第二次返回 200 和 `{"received":{"name":"Gora"}}`。两次响应都应包含 `Access-Control-Allow-Origin: http://localhost:5173`。

只把来源端口改为 5174，再次预检。

```sh
curl -i -X OPTIONS "$url" \
  -H 'Origin: http://localhost:5174' \
  -H 'Access-Control-Request-Method: POST' \
  -H 'Access-Control-Request-Headers: content-type'
```

预期返回 403，响应中没有跨域许可头。`curl` 不执行浏览器的跨域限制，直接发出 POST 仍可能得到 200。可用[语言规范](../spec/01-language.md)核对允许来源和请求头的规则。
