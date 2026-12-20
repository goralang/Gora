// Package diag renders source diagnostics independently of the compiler stage.
package diag

import (
	"fmt"
	"strings"
	"unicode/utf8"
)

type Error struct {
	Code   string
	Offset int // zero-based UTF-8 byte offset
	Arg    string
}

var messages = map[string][2]string{
	"E001": {"unknown character %q", "无法识别的字符 %q"},
	"E002": {"unclosed string literal", "字符串字面量未闭合"},
	"E003": {"missing %q", "缺失对应的闭合符号 %q"},
	"E004": {"unexpected token %q", "非预期的词法单元 %q"},
	"E005": {"expected %q", "预期符号 %q"},
	"E006": {"invalid port number", "无效的端口号"},
	"E007": {"invalid route path", "无效的路由路径"},
	"E008": {"expected valid JSON response status after \"ret\"", "\"ret\" 后缺少有效的 JSON 响应状态码"},
	"E009": {"duplicate route %q", "重复的路由 %q"},
	"E010": {"duplicate key %q", "重复的键 %q"},
}

func (e *Error) message(lang string) string {
	pair := messages[e.Code]
	s := pair[0]
	if lang == "zh" {
		s = pair[1]
	}
	if strings.Contains(s, "%q") {
		return fmt.Sprintf(s, e.Arg)
	}
	return s
}

func (e *Error) Error() string { return e.Code + " " + e.message("en") }

func (e *Error) Render(path, source, lang string) string {
	before := source[:e.Offset]
	line := 1 + strings.Count(before, "\n")
	start := strings.LastIndexByte(before, '\n') + 1
	prefix := before[start:]
	col := 1 + utf8.RuneCountInString(prefix)
	snippet, _, _ := strings.Cut(source[start:], "\n")
	pad := strings.Map(func(r rune) rune {
		if r == '\t' {
			return r
		}
		return ' '
	}, prefix)
	return fmt.Sprintf("[%s] %s:%d:%d  %s\n%3d | %s\n%*s | %s^", e.Code, path, line, col, e.message(lang), line, strings.TrimSuffix(snippet, "\r"), max(3, len(fmt.Sprint(line))), "", pad)
}
