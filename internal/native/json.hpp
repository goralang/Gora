// Strings use JSON escapes, including UTF-16 surrogate pairs. As in the
// reference decoder, an isolated surrogate becomes a replacement character.
static int hex4(string_view raw, size_t& i) {
    int n = 0;
    for (int j = 0; j < 4; ++j) {
        require(i < raw.size());
        char c = raw[i++];
        n *= 16;
        if ('0' <= c && c <= '9') n += c-'0';
        else if ('a' <= c && c <= 'f') n += c-'a'+10;
        else if ('A' <= c && c <= 'F') n += c-'A'+10;
        else throw Failure{};
    }
    return n;
}

static V literal(string_view raw) {
    require(!raw.empty() && raw[0] == '"');
    string out;
    for (size_t i = 1; i < raw.size();) {
        unsigned char c = raw[i++];
        require(c >= 32);
        if (c == '"') {
            require(raw.find_first_not_of(" \n\r\t", i) == string::npos);
            return str(std::move(out));
        }
        if (c != '\\') {
            if (c < 128) out += char(c);
            else {
                --i;
                int r = decode(raw, i);
                encode(out, r < 0 ? 0xfffd : r);
            }
            continue;
        }
        require(i < raw.size());
        char e = raw[i++];
        switch (e) {
        case '"': case '/': case '\\': out += e; break;
        case 'b': out += '\b'; break;
        case 'f': out += '\f'; break;
        case 'n': out += '\n'; break;
        case 'r': out += '\r'; break;
        case 't': out += '\t'; break;
        case 'u': {
            int r = hex4(raw, i);
            if (0xd800 <= r && r <= 0xdbff && raw.substr(i,2) == "\\u") {
                size_t next = i+2;
                int low = hex4(raw, next);
                if (0xdc00 <= low && low <= 0xdfff) {
                    r = 0x10000 + (r-0xd800)*1024 + low-0xdc00;
                    i = next;
                }
            }
            encode(out, (0xd800 <= r && r <= 0xdfff) ? 0xfffd : r);
            break;
        }
        default: throw Failure{};
        }
    }
    throw Failure{};
}
static V decodeString(const List& a) {
    try { return result(true, literal(asText(a[0]))); }
    catch (Failure&) { return error("invalid JSON string"); }
}
static V encodeJSON(const List& a) {
    const auto& v = a[0];
    if (v.kind == Result) return error("expected JSON data");
    try {
        size_t left = limit;
        if (v.kind != Object) measure(v, left, 0);
        string out;
        display(out, v, true);
        require(out.size() <= limit);
        return result(true, str(std::move(out)));
    } catch (Failure&) { return error("data too large"); }
}

// HTTP input objects retain the original number tokens, including fractions
// and integers outside int64. Only a Gora field read converts a number.
#include <charconv>
struct BadInput {};
static V scalarInput(const V& v) {
    if (v.kind == Bool || v.kind == String) return v;
    if (v.kind == JSONNumber) {
        int64_t n;
        auto end = v.text->data()+v.text->size();
        auto parsed = std::from_chars(v.text->data(),end,n);
        if (parsed.ec == std::errc{} && parsed.ptr == end) return integer(n);
    }
    throw BadInput{};
}
static V inputField(const V& v, const string& key, bool strict) {
    V item = lookup(v,key,false);
    if (item.kind == None && !strict) return {};
    if (item.kind == Input) return item;
    if (item.kind != Array) return scalarInput(item);
    List items;
    for (const auto& x : list(item)) items.push_back(scalarInput(x));
    return array(std::move(items));
}
