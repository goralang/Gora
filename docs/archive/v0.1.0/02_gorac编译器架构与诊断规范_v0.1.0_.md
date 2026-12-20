# 02_gorac 编译器架构与诊断规范（v0.1.0）

- **编译器名称**：`gorac`
- **所属仓库**：`github.com/goralang/gora`
- **实现语言**：Go（第一代原型）
- **定位**：面向 `gorac` 编译器的前端架构、CLI 交互、诊断报错与工程目录规范。

## 一、编译流水线与 CLI 命令

### 1. 编译流水线
`源码 (.gr) → Lexer (词法分析) → Parser (语法分析) → AST (抽象语法树) → Codegen (Go 代码生成)`

### 2. CLI 命令规划
- `gorac run main.gr`：转译至临时目录并调用 `go run` 启动服务。
- `gorac build main.gr -o server`：转译并编译生成独立二进制可执行文件。
- `gorac emit main.gr`：仅输出生成的 `main.go` 源码（便于调试）。
- `--lang=zh`：可选参数，将错误提示切换为规范的中文书面描述。

## 二、项目目录结构

```text
gora/
├── go.mod                   # module github.com/goralang/gora
├── cmd/gorac/main.go        # CLI 入口
├── internal/
│   ├── lexer/               # 词法分析器
│   ├── parser/              # 语法分析器
│   ├── ast/                 # AST 节点定义
│   ├── codegen/             # Go 代码生成器
│   └── diag/                # 诊断与双语报错系统（E001~E008）
└── examples/main.gr         # 验收示例
```

## 三、诊断与报错格式规范

默认输出简洁的英文错误提示与源码定位箭头 `^`，支持通过 `--lang=zh` 切换中文。

### 英文（默认）
```text
[E003] main.gr:5:20  missing "}"
  5 |     GET "/ping" => {
    |                    ^
```

### 中文（`--lang=zh`）
```text
[E003] main.gr:5:20  缺失对应的闭合符号 "}"
  5 |     GET "/ping" => {
    |                    ^
```

## 四、正式版错误码表（`E001` ～ `E008`）

| 错误码 | 编译阶段 | 触发场景 | 默认英文提示 | 中文提示（`--lang=zh`） |
| :--- | :--- | :--- | :--- | :--- |
| **`E001`** | Lexer | 遇到无法识别的非法字符 | `unknown character "%s"` | `无法识别的字符 "%s"` |
| **`E002`** | Lexer | 字符串字面量引号未闭合 | `unclosed string literal` | `字符串字面量未闭合` |
| **`E003`** | Parser | 缺失对应的右括号 `}`、`)` 或 `]` | `missing "%s"` | `缺失对应的闭合符号 "%s"` |
| **`E004`** | Parser | 当前位置出现非预期的词法单元 | `unexpected token "%s"` | `非预期的词法单元 "%s"` |
| **`E005`** | Parser | 缺失必需的语法符号（如 `=>`、`=`） | `expected "%s"` | `预期符号 "%s"` |
| **`E006`** | Parser | `app` 后缺失有效端口号或格式错误 | `invalid port number` | `无效的端口号` |
| **`E007`** | Parser | 路由路径非字符串或未以 `/` 开头 | `invalid route path` | `无效的路由路径：必须为以 "/" 开头的字符串` |
| **`E008`** | Parser | `ret` 后缺失合法的 HTTP 状态码 | `expected status code after "ret"` | `"ret" 后缺少有效的 HTTP 状态码` |

## 五、Go 实现映射表

```go
var errorMessages = map[string]map[string]string{
	"en": {
		"E001": `unknown character "%s"`,
		"E002": `unclosed string literal`,
		"E003": `missing "%s"`,
		"E004": `unexpected token "%s"`,
		"E005": `expected "%s"`,
		"E006": `invalid port number`,
		"E007": `invalid route path`,
		"E008": `expected status code after "ret"`,
	},
	"zh": {
		"E001": `无法识别的字符 "%s"`,
		"E002": `字符串字面量未闭合`,
		"E003": `缺失对应的闭合符号 "%s"`,
		"E004": `非预期的词法单元 "%s"`,
		"E005": `预期符号 "%s"`,
		"E006": `无效的端口号`,
		"E007": `无效的路由路径：必须为以 "/" 开头的字符串`,
		"E008": `"ret" 后缺少有效的 HTTP 状态码`,
	},
}
```