# 实验性前端

[全部示例](../EXAMPLES.md) · [安装与构建](../../README.md)

## 查看编译器词法单元

这里的 `frontend` 只输出词法单元、语法树和诊断。完整编译流程见[自举指南](bootstrap.md)，LLVM 下的重建计划见[实施方案](../design/llvm.md)。

1.x 发布包附带[实验性前端](../../examples/frontend.gr)源码。用包内的 `gorac` 和本机 Go 工具链离线构建后，生成的 `frontend` 可独立运行。

```sh
work=$(mktemp -d)
./gorac build examples/frontend.gr -o "$work/frontend"
printf '// 中😀\r\nmain()=>{}' > "$work/input.gr"
"$work/frontend" --tokens "$work/input.gr"
```

标准输出是一个 JSON 数组，每对元素分别表示词法单元的原文和从 0 开始的 UTF-8 字节偏移。

```json
[["main",12],["(",16],[")",17],["=>",18],["{",20],["}",21],["",22]]
```

工具跳过空白和注释，保留字符串的引号与转义拼写。最后的空串表示文件结尾，偏移等于原文件字节数。只扫描指定文件，不检查语法或加载导入。需要查看空白、注释和行列时使用[词法查看工具](tools.md#查看词法单元与还原原文)。

成功返回 0。读取或扫描失败、结果超过 16 MiB 时返回 1，诊断写到标准错误。参数错误返回 2。两种失败都不会输出部分 JSON 或修改输入。上限和对照方法见[前端设计](../design/frontend.md)。

## 查看入口和库的语法树

在发布包解压目录构建前端。`--ast` 用于命令行入口或 HTTP 服务，`--ast --library` 用于单个库文件。两种模式都不会执行用户代码或加载导入。

```sh
work=$(mktemp -d)
./gorac build examples/frontend.gr -o "$work/frontend"
printf 'main()=>{}' > "$work/main.gr"
printf 'pub type T{x}' > "$work/model.gr"
"$work/frontend" --ast "$work/main.gr"
"$work/frontend" --ast --library "$work/model.gr"
```

两个命令分别输出一行 JSON。`Offset` 是从 0 开始的 UTF-8 字节偏移，`Body.End` 指向右花括号。

```json
{"Functions":[{"Name":"main","Offset":0,"Public":false,"Body":{"End":9}}]}
```

```json
{"Types":[{"Name":"T","Offset":9,"Public":true,"Fields":[{"Name":"x","Offset":11,"Kind":"","KindOffset":0}]}]}
```

把上面的 `model.gr` 当作入口会在 `pub` 处报告 E076。工具不会改用另一种模式重试。

可以用同一个工具查看[站点示例](../../examples/site.gr)的路由。下面的命令不启动服务，也不读取模板或静态文件。最后一行用 Python 3 提取第二条路由的模式和参数。

```sh
"$work/frontend" --ast examples/site.gr > "$work/site.json"
python3 -c 'import json, sys
route = json.load(open(sys.argv[1]))["Routes"][1]
print(route["Pattern"], route["Params"])' "$work/site.json"
```

输出为 `GET /hello/{name} ['name']`。把同一个路径注册两次可验证错误定位。以下命令的最后一步预期退出 1，标准输出为空。

```sh
printf 'app 80{GET "/"=>{}GET "/"=>{}}' > "$work/input.gr"
(cd "$work" && ./frontend --ast input.gr)
```

标准错误为 `[E009] input.gr:1:23 [22, 25)`。字节范围包含第二个路径的引号，结束位置不包含在内。

要验证工具能解析自己的源码，继续运行以下命令。两个文件分别记录入口和解析模块的抽象语法树。

```sh
"$work/frontend" --ast examples/frontend.gr > "$work/entry.json"
"$work/frontend" --ast --library examples/frontend/parser.gr > "$work/parser.json"
```

JSON 用于[前端对照测试](../design/frontend.md)，字段仍可能随开发调整。需要验证名称、类型和导入关系时使用 `gorac check`。
