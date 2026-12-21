# 运行示例

在解压目录执行 `./gorac version`。在源码仓库请先[构建编译器](../README.md#从源码构建)，将 `./gorac` 换成 `./bin/gorac`。指南使用 POSIX shell，修改示例前请保留副本。

## 选择执行方式

| 当前源码 | 命令 | 预期 |
| --- | --- | --- |
| 默认 Go 1.22+ | `./gorac run examples/words.gr` | 依次输出 `中😀 7` 和 `empty 0` |
| C++17 过渡后端 | `./gorac --backend=native run examples/words.gr` | 与 Go 输出相同 |
| LLVM，需 Clang | `./gorac --backend=llvm run examples/words.gr` | 与 Go 输出相同 |

v1.3.0 正式包仅支持前两种方式，服务使用 Go。当前源码的 [C++17 后端](guides/native.md)也已覆盖服务。[LLVM 后端](guides/llvm.md)可运行全部 15 个命令行示例和 8 个服务。试用站点可执行 `./gorac --backend=llvm run examples/site.gr`。

## 按任务选例子

| 指南 | 可以验证什么 |
| --- | --- |
| [命令行与文件](guides/cli.md) | 构造记录、定位 UTF-8 错误、传递参数与复制文件 |
| [本地模块与容器](guides/modules.md) | 转发结果、创建字典、遍历声明树和生成索引 |
| [HTTP 请求与响应](guides/http.md) | 路由、JSON、状态码、错误分支与并发求和 |
| [站点与热重载](guides/site.md) | 页面、布局、组件、静态资源和跨域请求 |
| [源码工具与格式化](guides/tools.md) | 运行 gorafmt、还原词法单元和检查码点位置 |
| [前端](guides/frontend.md) | 查看词法单元、语法树和首个诊断 |
| [编译器自举](guides/bootstrap.md) | 检查多文件程序、生成目标代码与连续重建 |

服务示例使用 8080 端口。`dev` 只监听本机，`run` 默认监听所有网络接口。切换示例前按 Ctrl+C 停止。
