// Package diag renders source diagnostics independently of the compiler stage.
package diag

import (
	"fmt"
	"strings"
	"unicode/utf8"
)

type Error struct {
	Code             string
	Offset           int    // zero-based UTF-8 byte offset
	Expected, Actual string // expected and actual types for E071/E075
	Arg              string
	Template         *TemplateLocation // Offset still points to the path in the .gr source
}

type TemplateLocation struct {
	Path, Source string
	Offset       int // byte offset within the HTML file
}

var messages = map[string][2]string{
	"E001": {"unknown character %q", "无法识别的字符 %q"},
	"E002": {"unclosed string literal", "字符串字面量未闭合"},
	"E003": {"missing %q", "缺失对应的闭合符号 %q"},
	"E004": {"unexpected token %q", "非预期的词法单元 %q"},
	"E005": {"expected %q", "预期符号 %q"},
	"E006": {"invalid port number", "无效的端口号"},
	"E007": {"invalid route path", "无效的路由路径"},
	"E008": {"expected valid HTTP response status after \"ret\"", "\"ret\" 后缺少有效的 HTTP 响应状态码"},
	"E009": {"duplicate route %q", "重复的路由 %q"},
	"E010": {"duplicate key %q", "重复的键 %q"},
	"E011": {"undefined variable %q", "未定义的变量 %q"},
	"E012": {"duplicate declaration %q", "重复声明 %q"},
	"E013": {"cannot assign to immutable variable %q", "不能修改不可变变量 %q"},
	"E014": {"incompatible types for %q", "类型不匹配 %q"},
	"E015": {"division or remainder by zero", "除数或取模的模数不能为零"},
	"E016": {"integer outside int64 range", "整数超出 int64 范围"},
	"E017": {"cannot modify global variable %q here", "此处不能修改全局变量 %q"},
	"E018": {"computation exceeds compiler limits", "计算超出编译器限制"},
	"E019": {"if condition must be boolean", "if 条件必须是布尔值"},
	"E020": {"not all paths return a value", "部分执行路径缺少返回值"},
	"E021": {"undefined function %q", "未定义的函数 %q"},
	"E022": {"wrong argument count for %q", "函数 %q 的参数数量不匹配"},
	"E023": {"unreachable statement", "无法执行的语句"},
	"E024": {"missing match arm %q", "缺少匹配分支 %q"},
	"E025": {"duplicate match arm %q", "重复的匹配分支 %q"},
	"E026": {"expected an ok or err result before ?", "? 前需要 ok 或 err 结果值"},
	"E027": {"err requires a string", "err 的参数必须为字符串"},
	"E028": {"expected a JSON object after status code", "状态码后需要 JSON 对象"},
	"E029": {"unknown object field %q", "对象没有字段 %q"},
	"E030": {"invalid, reserved or duplicate path parameter %q", "路径参数 %q 无效、重复或为保留名称"},
	"E031": {"conflicting route %q", "路由模式冲突 %q"},
	"E032": {"unknown request field %q", "请求没有字段 %q"},
	"E033": {"expected an array, string or channel", "loop 需要数组、字符串或通道"},
	"E034": {"index or slice out of bounds", "索引或切片越界"},
	"E035": {"expected a channel", "需要通道值"},
	"E036": {"concurrency is only supported inside a route", "并发操作仅支持在路由内使用"},
	"E037": {"cannot capture mutable variable %q in go", "go 块不能捕获外层可变变量 %q"},
	"E038": {"go blocks cannot return or launch nested tasks", "go 块不能返回或启动嵌套任务"},
	"E039": {"read the request body before starting a task", "请在启动任务前读取请求体"},
	"E040": {"undefined type %q", "未定义的类型 %q"},
	"E041": {"missing required field %q", "缺少必需字段 %q"},
	"E042": {"unknown constructor field %q", "构造时存在未知字段 %q"},
	"E043": {"main must have no parameters", "main 不能声明参数"},
	"E044": {"runtime operation %q is not allowed here", "此处不能使用运行时操作 %q"},
	"E045": {"HTTP file operations require a literal path", "HTTP 程序的文件路径必须为字符串字面量"},
	"E046": {"invalid HTML context or placeholder; use {{.name}}", "HTML 上下文或占位符无效，请使用 {{.name}}"},
	"E047": {"HTML placeholder and field do not match: %q", "HTML 占位符与字段不匹配：%q"},
	"E048": {"expected a literal static directory with relative path segments", "静态资源目录必须是由相对路径段组成的字符串字面量"},
	"E049": {"cannot embed static path %q; check permissions, file type and symbolic links", "无法嵌入静态路径 %q，请检查权限、文件类型和符号链接"},
	"E050": {"static assets exceed the limit of 16 MiB or 4096 files", "静态资源超过 16 MiB 或 4096 个文件的限制"},
	"E051": {"expected a literal HTTP or HTTPS origin without path, query or credentials", "cors 需要 HTTP 或 HTTPS 来源字面量，不能含路径、查询参数或凭据"},
	"E052": {"duplicate CORS origin %q", "重复的跨域来源 %q"},
	"E053": {"undefined view %q", "未定义的视图 %q"},
	"E054": {"template declaration %q requires an app", "模板声明 %q 需要 app 服务入口"},
	"E055": {"expected a relative .html view path, got %q", "视图路径必须是相对的 .html 文件路径，收到 %q"},
	"E056": {"cannot read view %q; check file existence, permissions, type and symbolic links", "无法读取视图 %q，请检查文件是否存在、权限、类型和符号链接"},
	"E057": {"view %q is not valid UTF-8", "视图 %q 不是有效的 UTF-8 文件"},
	"E058": {"view files exceed the 16 MiB limit at %q", "读取 %q 时视图文件总大小超过 16 MiB 限制"},
	"E059": {"view %q overlaps a public static directory", "视图 %q 与公开静态资源目录重叠"},
	"E060": {"expected a declared layout named %q", "未找到名为 %q 的布局声明"},
	"E061": {"expected a declared component named %q", "未找到名为 %q 的组件声明"},
	"E062": {"use {{content}} exactly once in a layout and nowhere else", "每个布局必须且只能包含一个 {{content}}，其他位置禁止使用"},
	"E063": {"cyclic component reference to %q", "组件 %q 存在循环引用"},
	"E064": {"invalid component reference or field binding %q", "无效的组件引用或字段映射 %q"},
	"E065": {"missing or unused binding for component field %q", "组件字段 %q 的映射缺失或未使用"},
	"E066": {"view composition exceeds depth, reference or size limit", "视图组合超过嵌套深度、引用次数或大小限制"},
	"E067": {"invalid if/range block; check else, end and the 32-level nesting limit", "模板条件或列表块无效，请检查 else、end 和 32 层嵌套限制"},
	"E068": {"invalid list scope; use {{.}} in a range body and do not nest ranges", "列表作用域无效，请在 range 正文中使用 {{.}}，禁止嵌套 range"},
	"E069": {"a template field cannot be both a list and a scalar", "同一模板字段不能同时用作列表和标量"},
	"E070": {"unknown field type %q", "未知字段类型 %q"},
	"E071": {"field %q expects %s, got %s", "字段 %q 需要 %s，实际为 %s"},
	"E072": {"cyclic record types: %q", "命名类型循环引用 %q"},
	"E073": {"invalid result type %q, use a scalar or record for ok and string or a record for err", "无效的结果类型 %q，ok 需要标量或命名类型，err 需要 string 或命名类型"},
	"E074": {"expected an ok or err result on return", "函数应返回 ok 或 err 结果"},
	"E075": {"result branch %q expects %s, got %s", "结果分支 %q 需要 %s，实际为 %s"},
	"E076": {"invalid declaration %q: libraries allow imports, types and non-main functions, pub requires a library", "无效声明 %q，库只允许导入、类型和非 main 函数，pub 仅用于库声明"},
	"E077": {"invalid local module path %q", "无效的本地模块路径 %q"},
	"E078": {"cannot load local module %q", "无法加载本地模块 %q"},
	"E079": {"import cycle %q", "循环导入 %q"},
	"E080": {"duplicate import %q", "重复导入 %q"},
	"E081": {"module limit exceeded: %q", "模块超出限制：%q"},
	"E082": {"unknown module alias %q", "未知模块别名 %q"},
	"E083": {"module does not export function %q", "模块未公开函数 %q"},
	"E084": {"unresolved module dependency %q", "模块依赖未解析 %q"},
	"E085": {"module does not export type %q", "模块未公开类型 %q"},
	"E086": {"public declaration exposes private type %q", "公开声明引用了私有类型 %q"},
	"E087": {"unknown standard library module %q", "未知标准库模块 %q"},
	"E088": {"native backend does not support %q", "原生后端暂不支持 %q"},
	"E089": {"LLVM backend does not support %q", "LLVM 后端暂不支持 %q"},
}

func (e *Error) message(lang string) string {
	pair := messages[e.Code]
	s := pair[0]
	if lang == "zh" {
		s = pair[1]
	}
	if e.Code == "E071" || e.Code == "E075" {
		return fmt.Sprintf(s, e.Arg, e.Expected, e.Actual)
	}
	if strings.Contains(s, "%q") {
		return fmt.Sprintf(s, e.Arg)
	}
	return s
}

func (e *Error) Error() string { return e.Code + " " + e.message("en") }

func (e *Error) Render(path, source, lang string) string {
	offset := e.Offset
	note := ""
	if loc := e.Template; loc != nil {
		where := "view declared at"
		if lang == "zh" {
			where = "视图声明于"
		}
		line, col := position(source, offset)
		note = fmt.Sprintf("\n%s %s:%d:%d", where, path, line, col)
		path, source, offset = loc.Path, loc.Source, loc.Offset
	}
	before := source[:offset]
	line, col := position(source, offset)
	start := strings.LastIndexByte(before, '\n') + 1
	prefix := before[start:]
	snippet, _, _ := strings.Cut(source[start:], "\n")
	pad := strings.Map(func(r rune) rune {
		if r == '\t' {
			return r
		}
		return ' '
	}, prefix)
	return fmt.Sprintf("[%s] %s:%d:%d  %s\n%3d | %s\n%*s | %s^", e.Code, path, line, col, e.message(lang), line, strings.TrimSuffix(snippet, "\r"), max(3, len(fmt.Sprint(line))), "", pad) + note
}

func position(source string, offset int) (int, int) {
	before := source[:offset]
	return 1 + strings.Count(before, "\n"), 1 + utf8.RuneCountInString(before[strings.LastIndexByte(before, '\n')+1:])
}
