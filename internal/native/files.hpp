static bool segment(string_view name) {
    if (name.empty() || name == "." || name == ".." || name.back() == '.' || name.back() == ' ') return false;
    for (size_t i = 0; i < name.size();) {
        int r = decode(name, i);
        if (r < 32 || (r >= 127 && r <= 159) || r == ':' || r == '\\') return false;
    }
    return true;
}
static bool linked(const fs::path& p) {
#ifdef _WIN32
    return GetFileAttributesW(p.c_str()) & FILE_ATTRIBUTE_REPARSE_POINT;
#else
    return fs::is_symlink(fs::symlink_status(p));
#endif
}

// Require exact directory entries even on case-insensitive filesystems.
// The caller supplies a trusted root, only the relative path is untrusted.
static fs::path localPath(const string& base, const string& rel) {
    require(base.find('\0') == string::npos);
    fs::path dir = fs::u8path(base);
    for (size_t i = 0;;) {
        size_t end = rel.find('/', i);
        string name = rel.substr(i,end-i);
        require(segment(name));
        bool found = false;
        for (const auto& entry : fs::directory_iterator(dir)) {
            if (entry.path().filename().u8string() == name) { found = true; break; }
        }
        require(found);
        dir /= fs::u8path(name);
        require(!linked(dir));
        if (end == string::npos) return dir;
        i = end+1;
    }
}
static V readLocal(const List& a) {
    if (a[0].kind != String || a[1].kind != String) return error("invalid path");
    try {
        auto p = localPath(asText(a[0]), asText(a[1]));
        require(fs::is_regular_file(p));
        return readFile({str(p.u8string())});
    } catch (...) { return error("expected a regular file"); }
}
static string base64(string_view s) {
    static constexpr char digits[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    string out;
    out.reserve(4*((s.size()+2)/3));
    for (size_t i = 0; i < s.size(); i += 3) {
        unsigned bits = (unsigned char)s[i] << 16;
        if (i+1 < s.size()) bits |= (unsigned char)s[i+1] << 8;
        if (i+2 < s.size()) bits |= (unsigned char)s[i+2];
        out += digits[bits >> 18];
        out += digits[(bits >> 12)&63];
        out += i+1 < s.size() ? digits[(bits >> 6)&63] : '=';
        out += i+2 < s.size() ? digits[bits&63] : '=';
    }
    return out;
}
struct TreeReader {
    size_t left = limit;
    V files = composite(Array);
    std::vector<std::pair<fs::path,string>> excluded;
    string message = "invalid file";

    void file(const fs::path& p, const string& key) {
        require(fs::is_regular_file(p));
        for (const auto& item : excluded) {
            if (fs::equivalent(p, item.first)) {
                message = "excluded: " + item.second;
                throw Failure{};
            }
        }
        if (files.node->items.size() >= 4096 || fs::file_size(p) > left) {
            message = "too large";
            throw Failure{};
        }
        std::ifstream input(p, std::ios::binary);
        require(input.is_open());
        string data;
        char buf[16384];
        while (input) {
            input.read(buf, sizeof buf);
            size_t n = input.gcount();
            if (n > left) { message = "too large"; throw Failure{}; }
            data.append(buf,n);
            left -= n;
        }
        require(input.eof() && !input.bad());
        // The budget applies to original bytes, before Base64 expansion.
        V row = composite(Array);
        row.node->items = {str(key), str(base64(data)), integer(data.size())};
        files.node->items.push_back(std::move(row));
    }
    void walk(const fs::path& root) {
        std::vector<string> todo{""};
        while (!todo.empty()) {
            auto key = std::move(todo.back());
            todo.pop_back();
            auto p = key.empty() ? root : root/fs::u8path(key);
            require(!linked(p));
            if (!fs::is_directory(p)) { file(p,key); continue; }
            size_t start = todo.size();
            for (const auto& entry : fs::directory_iterator(p)) {
                string name = entry.path().filename().u8string();
                if (name.front() == '.') continue;
                require(valid(name) && name.find('\\') == string::npos);
                todo.push_back(key.empty() ? name : key+"/"+name);
            }
            std::sort(todo.begin()+start, todo.end(), std::greater<string>());
        }
    }
};
static V readTree(const List& a) {
    if (a[0].kind != String || a[1].kind != String || a[2].kind != Array) return error("invalid input");
    TreeReader reader;
    try {
        reader.message = "expected a directory";
        auto dir = localPath(asText(a[0]),asText(a[1]));
        require(fs::is_directory(dir));
        reader.message = "invalid exclusion";
        for (const auto& name : list(a[2])) {
            reader.excluded.emplace_back(localPath(asText(a[0]),asText(name)),asText(name));
        }
        reader.message = "invalid file";
        reader.walk(dir);
        return result(true,std::move(reader.files));
    } catch (...) { return result(false,str(reader.message)); }
}
