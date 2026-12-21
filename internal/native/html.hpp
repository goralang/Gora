// Compile the restricted template language before writing any output. Only
// interpolate into HTML text, quoted plain attributes and URL attributes.
// Reject ambiguous contexts, including branches crossing a tag boundary.
struct Html {
    enum Mode { Text, Attribute, URL, Path, Query };
    struct Token {
        string_view text;
        string key;
        Mode mode = Text;
        bool root = false, range = false, block = false, action = false;
        size_t alternate = 0, end = 0;
    };
    const V& fields;
    std::vector<Token> tokens;
    string output;
    size_t work = 1000000;
    bool overflow = false;
    static string asciiLower(string_view s) {
        string t(s);
        for (char& c : t) if (c >= 'A' && c <= 'Z') c += 'a'-'A';
        return t;
    }
    static bool ident(char c) {
        return c == '_' || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9');
    }
    // Advance once through literal spans. A '>' inside a quoted value
    // does not end the tag and cannot turn an attribute into text.
    bool tag = false;
    char quote = 0;
    size_t quotedAt = 0;
    void advance(string_view s, size_t start, size_t end) {
        for (size_t i = start; i < end; ++i) {
            char c = s[i];
            if (quote) {
                if (quote == c) quote = 0;
            } else if (c == '<') tag = true;
            else if (c == '>') tag = false;
            else if (tag && (c == '"' || c == '\'')) {
                quote = c;
                quotedAt = i;
            }
        }
    }
    Mode context(string_view s, size_t pos, size_t after) const {
        if (!tag) return Text;
        size_t q = quotedAt;
        require(quote && q > 1 && s[q-1] == '=');
        size_t at = q-1;
        while (at && (ident(s[at-1]) || s[at-1]=='-')) --at;
        require(at && string_view(" \n\r\t").find(s[at-1]) != string_view::npos);
        auto name = asciiLower(s.substr(at,q-1-at));
        if (name == "href" || name == "src" || name == "action" || name == "poster") {
            auto prefix = s.substr(q+1,pos-q-1);
            if (prefix.empty()) {
                require(after < s.size() && s[after] == quote);
                return URL;
            }
            if (prefix.find_first_of("?#") != string_view::npos) return Query;
            require(prefix.find('/') != string_view::npos);
            return Path;
        }
        require(name == "title" || name == "alt" || name == "id" || name == "class" ||
                name == "value" || name == "name" || name == "placeholder" ||
                name.compare(0,5,"aria-") == 0 || name.compare(0,5,"data-") == 0);
        return Attribute;
    }
    void parse(string_view s) {
        auto folded = asciiLower(s);
        for (auto name : {"<script","<style","<!--","<iframe","<noscript","<xmp","<plaintext"}) {
            require(folded.find(name) == string::npos);
        }
        std::vector<size_t> stack;
        bool inList = false;
        size_t pos = 0;
        while (pos < s.size()) {
            auto at = s.find("{{",pos);
            advance(s,pos,std::min(at,s.size()));
            if (at != pos) tokens.push_back({s.substr(pos,at-pos)});
            if (at == string_view::npos) break;
            size_t close = s.find("}}",at+2);
            require(close != string_view::npos && tokens.size() < 1000000);
            auto expr = s.substr(at+2,close-at-2);
            pos = close+2;
            Token t{};
            t.action = true;
            t.mode = context(s,at,pos);
            if (expr == "else" || expr == "end") {
                require(t.mode == Text && !stack.empty());
                auto& opener = tokens[stack.back()];
                if (expr == "else") {
                    require(!opener.alternate);
                    opener.alternate = tokens.size();
                } else {
                    if (!opener.alternate) opener.alternate = tokens.size();
                    opener.end = tokens.size();
                    if (opener.range) inList = false;
                    stack.pop_back();
                }
            } else {
                t.range = expr.substr(0,6) == "range ";
                t.block = t.range || expr.substr(0,3) == "if ";
                if (t.block) {
                    require(t.mode == Text && stack.size() < 32);
                    stack.push_back(tokens.size());
                    expr.remove_prefix(t.range ? 6 : 3);
                }
                t.root = expr.substr(0,1) == "$";
                if (t.root) expr.remove_prefix(1);
                require(expr.substr(0,1) == ".");
                expr.remove_prefix(1);
                require(std::all_of(expr.begin(),expr.end(),ident));
                t.key = string(expr);
                if (t.range) {
                    require(!inList && !expr.empty());
                    inList = true;
                    size_t n = list(lookup(fields,t.key,true)).size();
                    charge(work,n);
                }
            }
            tokens.push_back(std::move(t));
        }
        require(stack.empty() && !quote && !tag);
    }
    void write(string_view s) {
        if (s.size() > limit-output.size()) { overflow = true; throw Failure{}; }
        output += s;
    }
    void escaped(string_view s, Mode mode) {
        if (mode == URL) {
            size_t colon = s.find(':');
            if (colon < s.find('/')) {
                auto protocol = asciiLower(s.substr(0,colon));
                if (protocol != "https" && protocol != "http" && protocol != "mailto") {
                    write("#ZgotmplZ");
                    return;
                }
            }
        }
        for (size_t i = 0; i < s.size(); ++i) {
            unsigned char c = s[i];
            if (mode >= URL && !ident(c) && string_view("-.~").find(c)==string_view::npos) {
                bool percent = c == '%' && i+2 < s.size() &&
                    std::isxdigit((unsigned char)s[i+1]) && std::isxdigit((unsigned char)s[i+2]);
                if (mode == Query || (!percent && string_view("!#$&*+,/:;=?@[]").find(c)==string_view::npos)) {
                    const char* hex = "0123456789abcdef";
                    char code[] = {'%', hex[c>>4], hex[c&15]};
                    write(string_view(code,3));
                    continue;
                }
            }
            switch (c) {
            case '<': write("&lt;"); break;
            case '>': write("&gt;"); break;
            case '"': write("&#34;"); break;
            case '\'': write("&#39;"); break;
            case '&': write("&amp;"); break;
            case '+': write("&#43;"); break;
            case 0: write("\xef\xbf\xbd"); break;
            default: write(s.substr(i,1));
            }
        }
    }
    void render(size_t first, size_t end, const V* item) {
        for (size_t i = first; i < end; ++i) {
            const auto& t = tokens[i];
            if (!t.action) { write(t.text); continue; }
            require(!item || t.root || t.key.empty());
            V v = item && !t.root ? *item : lookup(fields,t.key,true);
            if (!t.block) {
                require(v.kind <= String);
                string value;
                display(value,v);
                escaped(value,t.mode);
            } else {
                if (t.range && !list(v).empty()) {
                    for (const auto& x : list(v)) render(i+1,t.alternate,&x);
                } else if (!t.range && truth(v)) render(i+1,t.alternate,item);
                else if (t.alternate < t.end) render(t.alternate+1,t.end,item);
                i = t.end;
            }
        }
    }
};
static V renderHTML(const List& a) {
    if (a[0].kind != String || a[1].kind != Dict) return error("invalid template input");
    if (asText(a[0]).find("{{") == string::npos) return result(true,a[0]);
    Html html{a[1]};
    try {
        html.parse(asText(a[0]));
        html.render(0,html.tokens.size(),nullptr);
        return result(true,str(std::move(html.output)));
    } catch (Failure&) {
        return error(html.overflow ? "rendered HTML too large" : "invalid template");
    }
}
