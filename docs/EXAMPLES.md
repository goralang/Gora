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
| [采样服务与日志脱敏](guides/http.md#采样服务与日志脱敏) | 2.3 开发版。用时间、随机数与数学函数处理请求，用固定事件名记录状态与耗时 |
| [检查端口配置](guides/cli.md#检查端口配置) | 文本配置、错误传播。2.3 开发版可用 [`--json`](guides/cli.md#读取-json-配置) 验证环境变量、限量读取与字段类型 |
| [命令行与文件](guides/cli.md) | 构造记录、定位 UTF-8 错误、传递参数与复制文件 |
| [本地模块与容器](guides/modules.md) | 转发结果、创建字典、遍历声明树和生成索引 |
| [HTTP 请求与响应](guides/http.md) | 路由、JSON、状态码、错误分支与并发求和 |
| [站点与热重载](guides/site.md) | 页面、布局、组件、静态资源和跨域请求 |
| [源码工具与格式化](guides/tools.md) | 运行 gorafmt、还原词法单元和检查码点位置 |
| [前端](guides/frontend.md) | 查看词法单元、语法树和首个诊断 |
| [编译器自举](guides/llvm.md#自举编译器) | 检查多文件程序、生成目标代码与连续重建 |

服务示例使用 8080 端口。`dev` 只监听本机，`run` 默认监听所有网络接口。切换示例前按 Ctrl+C 停止。
