// Parse one bounded, UTF-8 JSON body on the first read of request.json.
// Keep input objects distinct from Gora records, dictionaries and arrays.
namespace web {
struct Decoder {
    string_view s;
    size_t pos = 0;

    char peek() const { return pos < s.size() ? s[pos] : 0; }
    bool take(char c) {
        if (peek() != c) return false;
        ++pos;
        return true;
    }
    void spaces() {
        while (take(' ') || take('\r') || take('\n') || take('\t')) {}
    }
    bool digit() const { return '0' <= peek() && peek() <= '9'; }
    void digits() {
        require(digit());
        while (digit()) ++pos;
    }
    V numeric() {
        size_t start = pos;
        take('-');
        if (!take('0')) digits();
        if (take('.')) digits();
        if (take('E') || take('e')) {
            if (!take('+')) take('-');
            digits();
        }
        V n = str(string(s.substr(start,pos-start)));
        n.kind = JSONNumber;
        return n;
    }
    V quotedString() {
        size_t start = pos;
        require(take('"'));
        while (pos < s.size()) {
            if (take('"')) return literal(s.substr(start,pos-start));
            if (take('\\')) require(pos < s.size());
            ++pos;
        }
        throw Failure{};
    }
    V value(int depth) {
        require(depth <= 128);
        spaces();
        if (peek() == '"') return quotedString();
        if (take('{')) {
            V out = composite(Input);
            spaces();
            if (take('}')) return out;
            do {
                spaces();
                V key = quotedString();
                spaces();
                require(take(':'));
                put(*out.node,asText(key),value(depth+1));
                spaces();
            } while (take(','));
            require(take('}'));
            return out;
        }
        if (take('[')) {
            V out = composite(Array);
            spaces();
            if (take(']')) return out;
            do {
                out.node->items.push_back(value(depth+1));
                spaces();
            } while (take(','));
            require(take(']'));
            return out;
        }
        if (s.substr(pos,4) == "true") { pos += 4; return boolean(true); }
        if (s.substr(pos,5) == "false") { pos += 5; return boolean(false); }
        if (s.substr(pos,4) == "null") { pos += 4; return {}; }
        return numeric();
    }
    V parse() {
        try {
            require(valid(s));
            V out = value(0);
            spaces();
            require(out.kind == Input && pos == s.size());
            return out;
        } catch (Failure&) { throw BadInput{}; }
    }
};
}
