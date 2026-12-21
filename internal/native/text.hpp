// Decode one scalar, rejecting overlong encodings, surrogates and truncation.
static int decode(string_view s, size_t& pos) {
    if (pos >= s.size()) return -1;
    unsigned char c = s[pos++];
    if (c < 128) return c;
    if (c < 0xc2 || c > 0xf4) return -1;
    int n = c < 0xe0 ? 1 : c < 0xf0 ? 2 : 3;
    int r = c & (0x3f >> n);
    for (int i = 0; i < n; ++i) {
        if (pos == s.size()) return -1;
        unsigned char next = s[pos++];
        if ((next & 0xc0) != 0x80) return -1;
        r = (r << 6) | (next & 63);
    }
    if ((n == 2 && r < 0x800) || (n == 3 && r < 0x10000) ||
        (r >= 0xd800 && r <= 0xdfff) || r > 0x10ffff) return -1;
    return r;
}
static bool valid(string_view s) {
    for (size_t i = 0; i < s.size();) if (decode(s, i) < 0) return false;
    return true;
}
static int rune(string_view s, size_t& pos) {
    int r = decode(s, pos);
    require(r >= 0);
    return r;
}
static void encode(string& out, int r) {
    if (r < 128) { out += char(r); return; }
    int n = r < 0x800 ? 1 : r < 0x10000 ? 2 : 3;
    out += char((n == 1 ? 0xc0 : n == 2 ? 0xe0 : 0xf0) | (r >> (6*n)));
    while (n) { --n; out += char(0x80 | ((r >> (6*n)) & 63)); }
}
static Range properties(int r) {
    auto p = std::lower_bound(std::begin(ranges), std::end(ranges), r,
                              [](const Range& a, int b) { return a.last < b; });
    return p->first <= r ? *p : Range{};
}
static Range single(const List& a) {
    const auto& s = asText(a[0]);
    if (s.empty()) return {};
    size_t i = 0;
    int r = rune(s, i);
    return i == s.size() ? properties(r) : Range{};
}
static V isAlpha(const List& a) { return boolean(single(a).alpha); }
static V isDigit(const List& a) { return boolean(single(a).digit); }
static V convert(const string& s, bool up) {
    string out;
    for (size_t i = 0; i < s.size();) {
        int r = rune(s, i);
        auto p = properties(r);
        encode(out, r + (up ? p.upper : p.lower));
    }
    spend(out.size());
    return str(std::move(out));
}
static V lower(const List& a) { return convert(asText(a[0]), false); }
static V upper(const List& a) { return convert(asText(a[0]), true); }
static V trim(const List& a) {
    const auto& s = asText(a[0]);
    size_t start = s.size(), end = 0;
    for (size_t i = 0; i < s.size();) {
        size_t at = i;
        int r = rune(s, i);
        if ((r >= 9 && r <= 13) || r == 32 || r == 0x85 || r == 0xa0 || r == 0x1680 ||
            (r >= 0x2000 && r <= 0x200a) || r == 0x2028 || r == 0x2029 ||
            r == 0x202f || r == 0x205f || r == 0x3000) continue;
        start = std::min(start, at);
        end = i;
    }
    spend(end > start ? end-start : 0);
    return str(s.substr(start, end > start ? end - start : 0));
}
static V runeCount(const List& a) {
    const auto& s = asText(a[0]);
    int64_t n = 0;
    for (size_t i = 0; i < s.size(); ++n) rune(s, i);
    return integer(n);
}
static V length(const List& a) {
    return a[0].kind == Array ? integer(list(a[0]).size()) : runeCount(a);
}
static V byteLength(const List& a) { return integer(asText(a[0]).size()); }
static V byteSlice(const List& a) {
    const auto& s = asText(a[0]);
    int64_t lo = number(a[1]), hi = number(a[2]);
    auto boundary = [&](size_t i) { return i == s.size() || (s[i] & 0xc0) != 0x80; };
    require(lo >= 0 && hi >= lo && size_t(hi) <= s.size() && boundary(lo) && boundary(hi));
    return str(s.substr(lo, hi-lo));
}
struct Access { V base, lo, hi; };
static V access(const Access& a, bool slice, bool hasLo, bool hasHi) {
    const V& v = a.base;
    if (v.kind == Input && !slice) return inputField(v,asText(a.lo),false);
    if (v.kind == Dict || v.kind == Record || v.kind == Object) {
        require(!slice);
        return lookup(v, asText(a.lo), false);
    }
    int64_t lo = hasLo ? number(a.lo) : 0, hi = hasHi ? number(a.hi) : 0;
    require(lo >= 0 && (!hasHi || hi >= lo));
    if (v.kind == Array) {
        const auto& xs = list(v);
        if (!slice) return xs.at(lo);
        if (!hasHi) hi = xs.size();
        require(lo <= hi && size_t(hi) <= xs.size());
        V out = composite(Array);
        out.node->items.assign(xs.begin()+lo, xs.begin()+hi);
        return out;
    }
    const auto& s = asText(v);
    size_t i = 0;
    for (int64_t n = 0; n < lo; ++n) rune(s, i);
    size_t start = i;
    if (!slice) rune(s, i);
    else if (!hasHi) i = s.size();
    else for (int64_t n = lo; n < hi; ++n) rune(s, i);
    return str(s.substr(start, i-start));
}

struct Iterator {
    V source;
    size_t pos = 0;
    static inline thread_local size_t chars = 0, steps = 0;
    explicit Iterator(V v): source(std::move(v)) {}
    V pending;
    bool more() {
        if (active) {
            require(++active->iterations <= 1000000);
            active->tick();
            if (source.kind == Channel) return active->nextChannel(source,pending);
        }
        if (source.kind == String) return pos < source.text->size();
        if (!active) require(++steps <= 1000000);
        return pos < list(source).size();
    }
    V next() {
        if (source.kind == Channel) return std::move(pending);
        if (source.kind == Array) return source.node->items[pos++];
        if (!active) require(++chars <= limit);
        size_t start = pos;
        rune(*source.text, pos);
        return str(source.text->substr(start, pos-start));
    }
};

static V contains(const List& a) { return boolean(asText(a[0]).find(asText(a[1])) != string::npos); }
static V startsWith(const List& a) { return boolean(asText(a[0]).find(asText(a[1])) == 0); }
static V endsWith(const List& a) {
    const auto& s = asText(a[0]);
    const auto& end = asText(a[1]);
    return boolean(s.size() >= end.size() && s.compare(s.size()-end.size(),end.size(),end) == 0);
}
static V split(const List& a) {
    const auto& s = asText(a[0]);
    const auto& sep = asText(a[1]);
    size_t i = 0;
    List items;
    if (sep.empty()) {
        while (i < s.size()) {
            require(items.size() + 3 <= limit/16);
            size_t start = i;
            rune(s, i);
            items.push_back(str(s.substr(start, i-start)));
        }
    } else {
        for (;;) {
            require(items.size() < limit/16);
            size_t end = s.find(sep, i);
            items.push_back(str(s.substr(i, end-i)));
            if (end == string::npos) break;
            i = end + sep.size();
        }
    }
    return array(std::move(items));
}
static void add(string& out, string_view s) {
    require(out.size() <= limit && s.size() <= limit - out.size());
    out += s;
}
static V join(const List& a) {
    const auto& sep = asText(a[1]);
    string out;
    bool first = true;
    for (const auto& item : list(a[0])) {
        if (!first) add(out, sep);
        add(out, asText(item));
        first = false;
    }
    spend(out.size());
    return str(std::move(out));
}
static V replaceAll(const List& a) {
    string_view s = asText(a[0]), from = asText(a[1]), to = asText(a[2]);
    string out;
    if (from.empty()) {
        add(out, to);
        for (size_t i = 0; i < s.size();) {
            size_t start = i;
            rune(s, i);
            add(out, s.substr(start, i-start));
            add(out, to);
        }
    } else {
        for (;;) {
            auto end = s.find(from);
            add(out, s.substr(0, end));
            if (end == string::npos) break;
            add(out, to);
            s.remove_prefix(end + from.size());
        }
    }
    spend(out.size());
    return str(std::move(out));
}
