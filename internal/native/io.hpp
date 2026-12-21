#include <sys/stat.h>
#include <filesystem>
#include <fstream>
#include <cctype>
namespace fs = std::filesystem;
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <fcntl.h>
#include <io.h>
#define GORA_MAIN wmain(int argc, wchar_t** argv)
#else
#include <unistd.h>
#define GORA_MAIN main(int argc, char** argv)
#endif

static List arguments;
static V args(const List&) {
    V v = composite(Array);
    v.node->items = arguments;
    return v;
}
[[noreturn]] static void quit(const List& a) {
    int64_t n = number(a[0]);
    require(n >= 0 && n <= 255);
    throw Exit{int(n)};
}

static void quoted(string& out, string_view s) {
    out += '"';
    for (size_t i = 0; i < s.size();) {
        size_t start = i;
        int c = rune(s, i);
        switch (c) {
        case '"': out += "\\\""; break;
        case '\\': out += "\\\\"; break;
        case '\b': out += "\\b"; break;
        case '\f': out += "\\f"; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
        default:
            if (c < 32 || c == '<' || c == '>' || c == '&' || c == 0x2028 || c == 0x2029) {
                char buf[8];
                std::snprintf(buf, sizeof buf, "\\u%04x", unsigned(c));
                out += buf;
            } else out += s.substr(start, i-start);
        }
    }
    out += '"';
}

// Dictionary display uses insertion order and JSON values. Record and object
// display sorts field names regardless of constructor argument order.
static void display(string& out, const V& v, bool json = false) {
    if (json) require(out.size() <= limit);
    switch (v.kind) {
    case Channel: case Request: throw Failure{};
    case JSONNumber: out += *v.text; return;
    case None: out += json ? "null" : "none"; return;
    case Int: out += std::to_string(v.n); return;
    case Bool: out += v.n ? "true" : "false"; return;
    case String:
        if (json) quoted(out, *v.text);
        else out += *v.text;
        return;
    case Result:
        out += v.n ? "{true " : "{false ";
        display(out, v.node->items[0]);
        out += '}';
        return;
    case Array:
        out += '[';
        for (size_t i = 0; i < list(v).size(); ++i) {
            if (i) out += json ? ',' : ' ';
            display(out, list(v)[i], json);
        }
        out += ']';
        return;
    default: break;
    }
    bool dict = v.kind == Dict && !json;
    bool record = v.kind == Record && !json;
    if (record) out += "{" + v.node->type + " ";
    auto names = v.node->names;
    if (!dict) std::sort(names.begin(), names.end());
    out += (dict || json) ? "{" : "map[";
    bool first = true;
    for (const auto& key : names) {
        if (!first) out += json ? "," : dict ? ", " : " ";
        if (dict || json) quoted(out, key);
        else out += key;
        out += (dict && !json) ? ": " : ":";
        display(out, v.node->items[v.node->index.at(key)], dict || json);
        first = false;
    }
    out += (dict || json) ? '}' : ']';
    if (record) out += '}';
}

static bool writeStream(FILE* stream, const string& s) {
    return std::fwrite(s.data(), 1, s.size(), stream) == s.size() && std::fflush(stream) == 0;
}
static void printLine(const List& a) {
    size_t left = limit;
    string out;
    bool first = true;
    for (const auto& item : a) {
        auto v = &item;
        while (v->kind == Result) v = &v->node->items[0];
        if (v->kind == Array || v->kind == Dict || v->kind == Record) measure(*v, left, 0);
        if (!first) out += ' ';
        display(out, item);
        first = false;
    }
    out += '\n';
    writeStream(stdout, out);
}
static V writeText(FILE* stream, const V& v) {
    if (v.kind != String || !valid(*v.text)) return error("expected UTF-8 text");
    if (!writeStream(stream, *v.text)) return error("cannot write output");
    return result(true, {});
}
static V stderrText(const List& a) { return writeText(stderr, a[0]); }
static V stdoutText(const List& a) { return writeText(stdout, a[0]); }

static V readFile(const List& a) {
    if (a[0].kind != String) return error("expected a file path");
    const auto& name = asText(a[0]);
#ifdef _WIN32
    if (name.find('\0') != string::npos) return error("expected a regular file");
    auto path = fs::u8path(name);
    std::error_code ec;
    if (!fs::is_regular_file(path, ec)) return error("expected a regular file");
    std::unique_ptr<FILE, int (*)(FILE*)> file(_wfopen(path.c_str(), L"rb"), std::fclose);
    if (!file) return error("cannot open file");
#else
    struct stat info;
    if (name.find('\0') != string::npos || stat(name.c_str(), &info) || !S_ISREG(info.st_mode))
        return error("expected a regular file");
    std::unique_ptr<FILE, int (*)(FILE*)> file(std::fopen(name.c_str(), "rb"), std::fclose);
    if (!file) return error("cannot open file");
    if (fstat(fileno(file.get()), &info) || !S_ISREG(info.st_mode))
        return error("expected a regular file");
#endif
    string data;
    char buf[16384];
    while (size_t n = std::fread(buf, 1, sizeof buf, file.get())) {
        if (n > limit - data.size()) return error("file too large");
        data.append(buf, n);
    }
    if (std::ferror(file.get())) return error("cannot read file");
    if (!valid(data)) return error("invalid UTF-8");
    return result(true, str(std::move(data)));
}
static V readLines(const List& a) {
    V file = readFile(a);
    if (!file.n) return file;
    const auto& s = asText(file.node->items[0]);
    V lines = composite(Array);
    for (size_t i = 0; i < s.size();) {
        if (lines.node->items.size() >= 65536) return error("too many lines");
        auto end = s.find('\n', i);
        size_t count = end == string::npos ? s.size()-i : end-i;
        if (end != string::npos && count && s[end-1] == '\r') --count;
        lines.node->items.push_back(str(s.substr(i, count)));
        if (end == string::npos) break;
        i = end+1;
    }
    return result(true, std::move(lines));
}

// Publish only after all bytes and the close have succeeded. Never write
// through a destination symlink or leave a partially written target.
static V writeFile(const List& a) {
    if (a[0].kind != String || a[1].kind != String) return error("expected a file path and text");
    const auto& name = asText(a[0]);
    const auto& data = asText(a[1]);
    if (data.size() > limit) return error("file too large");
    if (name.find('\0') != string::npos) return error("cannot write file");
#ifdef _WIN32
    auto dest = fs::u8path(name);
    DWORD flags = GetFileAttributesW(dest.c_str());
    if (flags != INVALID_FILE_ATTRIBUTES && (flags & (FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)))
        return error("expected a regular file");
    fs::path temp;
    HANDLE fd = INVALID_HANDLE_VALUE;
    for (unsigned i = 0; i < 128 && fd == INVALID_HANDLE_VALUE; ++i) {
        temp = dest.parent_path() / (L".gora-" + std::to_wstring(GetCurrentProcessId()) + L"-" + std::to_wstring(i));
        if (temp == dest) continue;
        fd = CreateFileW(temp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
    }
    if (fd == INVALID_HANDLE_VALUE) return error("cannot create file");
    DWORD done = 0;
    bool ok = WriteFile(fd, data.data(), DWORD(data.size()), &done, nullptr) && done == data.size();
    if (!CloseHandle(fd) || !ok || !MoveFileExW(temp.c_str(),dest.c_str(),MOVEFILE_REPLACE_EXISTING)) {
        DeleteFileW(temp.c_str());
        return error("cannot write file");
    }
#else
    struct stat info;
    if (!lstat(name.c_str(), &info) && !S_ISREG(info.st_mode)) return error("expected a regular file");
    string temp = name.substr(0, name.rfind('/') + 1) + ".gora-XXXXXX";
    int fd = mkstemp(temp.data());
    if (fd < 0) return error("cannot create file");
    size_t done = 0;
    while (done < data.size()) {
        ssize_t n = write(fd, data.data()+done, data.size()-done);
        if (n <= 0) break;
        done += size_t(n);
    }
    if (close(fd) || done != data.size() || std::rename(temp.c_str(), name.c_str())) {
        unlink(temp.c_str());
        return error("cannot write file");
    }
#endif
    return result(true, {});
}
static V writeLines(const List& a) {
    if (a[1].kind != Array) return error("expected an array of strings");
    string data;
    for (const V& line : list(a[1])) {
        if (line.kind != String) return error("expected an array of strings");
        if (line.text->size() >= limit - data.size()) return error("file too large");
        if (!valid(*line.text)) return error("invalid UTF-8");
        data += *line.text;
        data += '\n';
    }
    return writeFile({a[0], str(std::move(data))});
}

#ifdef _WIN32
static void startup(int argc, wchar_t** argv) {
    _setmode(_fileno(stdout), _O_BINARY);
    _setmode(_fileno(stderr), _O_BINARY);
    for (int i = 1; i < argc; ++i) arguments.push_back(str(fs::path(argv[i]).u8string()));
}
#else
static void startup(int argc, char** argv) {
    for (int i = 1; i < argc; ++i) arguments.push_back(str(argv[i]));
}
#endif
static int failed() {
    std::fputs("Gora runtime error: invalid value or resource limit exceeded\n", stderr);
    return 1;
}
