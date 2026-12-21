// Embedded public assets. The server never resolves a request against the
// host filesystem. Decode the compiler's bounded chunks once at startup.
namespace web {
using Files = std::unordered_map<string,string>;
static string asset(std::initializer_list<string_view> chunks) {
    string data;
    const string_view alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    unsigned bits = 0, n = 0;
    for (auto chunk : chunks) {
        for (char c : chunk) {
            if (c == '=') break;
            auto digit = alphabet.find(c);
            require(digit != string_view::npos);
            bits = (bits<<6) | unsigned(digit);
            n += 6;
            if (n >= 8) {
                n -= 8;
                data += char(bits>>n);
            }
        }
    }
    return data;
}
struct Response {
    int status;
    string body;
    string type = "application/json; charset=utf-8";
};
static string mediaType(const string& name) {
    static const Files types = {
        {"css","text/css; charset=utf-8"},{"html","text/html; charset=utf-8"},
        {"htm","text/html; charset=utf-8"},{"txt","text/plain; charset=utf-8"},
        {"md","text/markdown; charset=utf-8"},{"csv","text/csv; charset=utf-8"},
        {"js","text/javascript; charset=utf-8"},{"mjs","text/javascript; charset=utf-8"},
        {"json","application/json"},{"xml","text/xml; charset=utf-8"},
        {"wasm","application/wasm"},{"pdf","application/pdf"},{"zip","application/zip"},
        {"gz","application/gzip"},{"tar","application/x-tar"},{"webmanifest","application/manifest+json"},
        {"ico","image/vnd.microsoft.icon"},{"jpg","image/jpeg"},{"jpeg","image/jpeg"},
        {"avif","image/avif"},{"gif","image/gif"},{"webp","image/webp"},
        {"svg","image/svg+xml"},{"png","image/png"},{"bmp","image/bmp"},
        {"woff2","font/woff2"},{"woff","font/woff"},{"ttf","font/ttf"},{"otf","font/otf"},
        {"mp3","audio/mpeg"},{"mp4","video/mp4"},{"webm","video/webm"},{"ogg","audio/ogg"}
    };
    auto dot = name.rfind('.');
    if (dot != string::npos) {
        auto it = types.find(Html::asciiLower(string_view(name).substr(dot+1)));
        if (it != types.end()) return it->second;
    }
    return "application/octet-stream";
}
struct Range {
    size_t start, size;
    string label(size_t total) const {
        return "bytes "+std::to_string(start)+"-"+std::to_string(start+size-1)+"/"+std::to_string(total);
    }
};
static bool ranges(string_view text, size_t total, std::vector<Range>& out) {
    if (text.substr(0,6) != "bytes=") return false;
    text.remove_prefix(6);
    auto number = [](string_view part, size_t& n) {
        if (part.empty()) return false;
        auto end = part.data()+part.size();
        auto parsed = std::from_chars(part.data(),end,n);
        return parsed.ec == std::errc{} && parsed.ptr == end;
    };
    size_t count = 0;
    while (!text.empty()) {
        auto comma = text.find(',');
        auto part = text.substr(0,comma);
        auto begin = part.find_first_not_of(" \t");
        if (begin == string_view::npos) return false;
        part = part.substr(begin,part.find_last_not_of(" \t")-begin+1);
        auto dash = part.find('-');
        if (dash == string_view::npos) return false;
        size_t a = 0, b = total-1;
        if (!dash) {
            size_t suffix = 0;
            if (!number(part.substr(1),suffix) || !suffix) return false;
            a = total-std::min(suffix,total);
        } else {
            if (!number(part.substr(0,dash),a)) return false;
            if (dash+1 < part.size() && (!number(part.substr(dash+1),b) || b < a)) return false;
            b = std::min(b,total-1);
        }
        if (a < total) {
            count += b-a+1;
            out.push_back({a,b-a+1});
            // Ignore excessive or overlapping ranges instead of amplifying them.
            if (count > total || out.size() > 64) { out.clear(); return true; }
        }
        if (comma == string_view::npos) break;
        text.remove_prefix(comma+1);
    }
    return !out.empty();
}
static Response serveFile(const string& name, const string& data, string_view range, string& extra) {
    auto type = mediaType(name);
    extra += "X-Content-Type-Options: nosniff\r\n";
    std::vector<Range> parts;
    if (!range.empty() && !data.empty() && !ranges(range,data.size(),parts)) {
        extra += "Content-Range: bytes */"+std::to_string(data.size())+"\r\n";
        return {416,"invalid range: failed to overlap\n","text/plain; charset=utf-8"};
    }
    extra += "Accept-Ranges: bytes\r\n";
    if (parts.empty()) return {200,data,type};
    if (parts.size()==1) {
        auto r = parts[0];
        extra += "Content-Range: "+r.label(data.size())+"\r\n";
        return {206,data.substr(r.start,r.size),type};
    }
    string boundary = "gora-range";
    for (size_t i=0; data.find(boundary)!=string::npos; ++i) {
        if (i==32) return {200,data,type};
        boundary += char('a'+i%26);
    }
    string body;
    for (auto r : parts) {
        body += "--"+boundary+"\r\nContent-Range: "+r.label(data.size())+"\r\nContent-Type: "+type+"\r\n\r\n";
        body.append(data,r.start,r.size);
        body += "\r\n";
    }
    body += "--"+boundary+"--\r\n";
    return {206,std::move(body),"multipart/byteranges; boundary="+boundary};
}
}
