# 本地模块与容器

[全部示例](../EXAMPLES.md) · [安装与构建](../../README.md)

从 2.2 起支持 [`pkg/` 导入、版本锁定和测试](projects.md)。

## 在两个文件之间调用函数

[modules.gr](../../examples/modules.gr) 通过 `import helper "lib/helper.gr"` 加载[库文件](../../examples/lib/helper.gr)，调用 `helper.twice(21)` 并打印 `42`。

```sh
./gorac fmt --check examples/modules.gr examples/lib/helper.gr
./gorac check examples/modules.gr
./gorac run examples/modules.gr
```

上述命令分别检查格式、检查语义、构建并运行。前两条无需安装 Clang。

编译时只传入口文件。库中的 `pub twice(n) => n + n` 去掉 `pub` 后，入口的 `twice` 调用处会报告 E083。导入路径和限制见[语言规范](../spec/01-language.md)。

## 跨模块转发成功值和错误值

在发布包解压目录运行[三文件示例](../../examples/words.gr)。[扫描模块](../../examples/lib/scan.gr)和入口分别用 `m` 和 `model` 导入[同一个类型库](../../examples/lib/model.gr)。`read_word` 直接转发 `scan.word` 的结果，入口再读取成功值或错误值的 `span.end`。

```sh
./gorac check examples/words.gr
./gorac run examples/words.gr
```

```text
中😀 7
empty 0
```

第一行的 `7` 是字符串占用的 UTF-8 字节数。第二次传入空字符串，扫描模块返回 `Diagnostic`，错误分支输出错误码和结束偏移。

### 试用多文件服务的自动重启

在发布包解压目录新建 `preview.gr`，写入下面的服务。先确认 8080 端口空闲。

```gora
import scan "examples/lib/scan.gr"

app 8080 {
    GET "/:text" (r) => {
        scan.word(r.text) ? {
            ok(t) => ret 200 t
            err(d) => ret 400 d
        }
    }
}
```

运行 `./gorac --lang=zh dev preview.gr`，看到 `serving` 后访问 [http://127.0.0.1:8080/abc](http://127.0.0.1:8080/abc)。响应中 `span.end` 为 `3`。在 `examples/lib/model.gr` 中把 `Span` 暂时改为私有类型，保存后会出现 E086，已有服务仍然可用。恢复 `pub type Span` 并保存，重新请求确认结果。无需修改 `preview.gr`。按 Ctrl+C 停止服务。

## 从源码生成类型索引

在发布包解压目录执行以下命令。请选择可替换的输出文件，示例会在成功时覆盖 `index.txt`。

```sh
./gorac check examples/symbols/main.gr
./gorac run examples/symbols/main.gr -- examples/positions/model.gr index.txt
cat index.txt
```

```text
Span start end line column
Token text span
Diagnostic code text span
```

[入口](../../examples/symbols/main.gr)调用 `fs.read_lines` 读取[输入文件](../../examples/positions/model.gr)，[解析模块](../../examples/symbols/parse.gr)用[词法单元和节点](../../examples/symbols/model.gr)表示声明。工具按源码顺序遍历声明树，最后用 `fs.write_lines` 写出索引。

工具只接受单行的 `[pub] type 名称 { 字段: 类型, ... }`，忽略空行与整行 `//` 注释。一个类型至少有一个字段，每个字段都需要类型名。只识别 ASCII 标识符，不解析函数、导入或多行声明，也不检查类型引用是否存在。

在输入副本第四行重复第一行，会打印 `duplicate type Span 4 10`。行列从 1 开始，列按 Unicode 码点计。参数数量错误退出 2，文件或声明错误退出 1，成功退出 0。失败后原有索引保持不变，空输入成功生成空文件。

## 按写入顺序读取字典

在发布包解压目录运行[字典示例](../../examples/dict.gr)。

```sh
./gorac fmt --check examples/dict.gr
./gorac check examples/dict.gr
./gorac run examples/dict.gr
```

```text
2 4 Token,Span
true false true
```

`Token` 的行号从 2 改为 4，先前保存的字典仍读到 2。覆盖不会把 `Token` 移到 `Span` 后面。`Span` 显式存了 `none`，`Other` 从未写入，只有前者通过 `dict.has` 检查。

2.9 还支持 `loop key, value in lines` 同时读取键和值，用 `len(lines)` 获取键数。`dict.get_or(lines, "Span", -1)` 会取到已存入的 `none`，只有读取 `"Other"` 才会选用 `-1`。参见[字典的缺键与空值](../spec/03-api.md#字典的缺键与空值)。

2.10 的[排名库](../../examples/receiving/ranking.gr)从同目录导入汇总库，再从 `std/sort` 导入排序函数。它只对数量数组求下标，读取原分组记录时仍能拿到首行和行数。参见[稳定排序](../spec/03-api.md#稳定排序)。

## 按节点编号遍历声明树

[tree.gr](../../examples/tree.gr) 从[节点库](../../examples/lib/node.gr)读取两个字段节点。`fields[] = len(nodes)` 先记下下一个节点的编号，`nodes[] = node` 再加入节点。`fields` 是子列表的局部副本，完成后用 `children[0] = fields` 写回。

```sh
./gorac fmt --check examples/tree.gr examples/lib/node.gr
./gorac check examples/tree.gr
./gorac run examples/tree.gr
```

输出应为 `Token text span`。把 `fields` 改成只读的 `let` 后，追加语句会报 E013。数组追加、替换和快照规则见[语言规范](../spec/01-language.md)。
