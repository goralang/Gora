// Escaping for the compiler's validated template actions. Parse the trusted
// markup separately. Values never change the context of subsequent actions.
struct Escape {
    enum Mode { Text, Name, URL, Path, Query, Srcset, JS, JSString, JSTemplate,
                JSRegexp, CSS, CSSString, Skip };
    Mode mode = Text;
    char delimiter = 0; // space represents an unquoted HTML attribute

    static string asciiLower(string_view s) {
        string t(s);
        for (char& c : t) if (c >= 'A' && c <= 'Z') c += 'a'-'A';
        return t;
    }
    static bool alpha(char c) { return ('a'<=c && c<='z') || ('A'<=c && c<='Z'); }
    static bool ident(char c) { return c == '_' || alpha(c) || ('0'<=c && c<='9'); }
    static bool space(char c) { return string_view(" \t\n\f\r").find(c)!=string_view::npos; }
    static bool hex(unsigned char c) { return std::isxdigit(c) != 0; }
    static Mode attribute(string name) {
        if (name.compare(0,5,"data-")==0) name.erase(0,5);
        else if (auto i = name.find(':'); i != string::npos) {
            if (name.substr(0,i) == "xmlns") return URL;
            name.erase(0,i+1);
        }
        if (name.compare(0,2,"on")==0) return JS;
        if (name=="style") return CSS;
        if (name=="srcset") return Srcset;
        for (auto key : {"href","action","formaction","background","cite","classid","codebase",
                         "data","icon","longdesc","manifest","poster","profile","usemap","xmlns","archive"})
            if (name == key) return URL;
        for (auto word : {"src","uri","url"}) if (name.find(word)!=string::npos) return URL;
        return Text;
    }
    static bool allowed(string_view url) {
        size_t colon = url.find(':');
        if (colon >= url.find('/')) return true;
        auto protocol = asciiLower(url.substr(0,colon));
        return protocol=="https" || protocol=="http" || protocol=="mailto";
    }
    static string url(string_view s, Mode mode) {
        if (mode==URL && !allowed(s)) return "#ZgotmplZ";
        string out;
        for (size_t i=0; i<s.size(); ++i) {
            unsigned char c = s[i];
            bool safe = ident(c) || string_view("-.~").find(c)!=string_view::npos;
            if (mode!=Query) safe = safe || string_view("!#$&*+,/:;=?@[]").find(c)!=string_view::npos ||
                (c=='%' && i+2<s.size() && hex(s[i+1]) && hex(s[i+2]));
            if (safe) out += char(c);
            else {
                const char* digits = "0123456789abcdef";
                out += '%';
                out += digits[c>>4];
                out += digits[c&15];
            }
        }
        return out;
    }
    static string srcset(string_view s) {
        string out;
        for (;;) {
            auto end = s.find(',');
            auto item = s.substr(0,end);
            size_t i=0;
            while (i<item.size() && space(item[i])) ++i;
            size_t at=i;
            while (i<item.size() && !space(item[i])) ++i;
            auto path = item.substr(at,i-at);
            auto size = item.substr(i);
            if (allowed(path) && std::all_of(size.begin(),size.end(),[](char c) {
                    return space(c) || (ident(c) && c!='_');
                })) {
                out += item.substr(0,at);
                out += url(path,Path);
                out += size;
            } else out += "#ZgotmplZ";
            if (end==string_view::npos) break;
            out += ',';
            s.remove_prefix(end+1);
        }
        return out;
    }
    static string js(string_view s, Mode mode) {
        if (mode==JSRegexp && s.empty()) return "(?:)";
        string out;
        for (size_t i=0; i<s.size(); ++i) {
            unsigned char c=s[i];
            if (c==0xe2 && i+2<s.size() && (unsigned char)s[i+1]==0x80 &&
                ((unsigned char)s[i+2]==0xa8 || (unsigned char)s[i+2]==0xa9)) {
                out += (unsigned char)s[i+2]==0xa8 ? "\\u2028" : "\\u2029";
                i+=2;
            } else if (c=='\n') out+="\\n";
            else if (c=='\r') out+="\\r";
            else if (c=='\t') out+="\\t";
            else if (c=='\f') out+="\\f";
            else if (c=='\b') out+="\\b";
            else if (c=='/' || c=='\\' || (mode==JSRegexp && string_view("$()*-.?[]^{|}").find(c)!=string_view::npos)) {
                out+='\\'; out+=char(c);
            } else if (c<32 || string_view("<>&+'\"").find(c)!=string_view::npos ||
                       (c==96 && mode!=JSRegexp) || (mode==JSTemplate && string_view("${}").find(c)!=string_view::npos)) {
                char code[8];
                std::snprintf(code,sizeof code,"\\u%04x",unsigned(c));
                out+=code;
            } else out+=char(c);
        }
        return out;
    }
    static string css(string_view s, bool quoted) {
        if (!quoted) {
            string word;
            for (char c : s) {
                if (string_view("\"'()/<>;@[]\\`{}").find(c)!=string_view::npos) return "ZgotmplZ";
                if (ident(c) || c=='-') word+=c;
            }
            word = asciiLower(word);
            if (word.find("--")!=string::npos || word.find("expression")!=string::npos ||
                word.find("mozbinding")!=string::npos) return "ZgotmplZ";
            return string(s);
        }
        if (!allowed(s)) return "#ZgotmplZ";
        string out;
        for (size_t i=0; i<s.size(); ++i) {
            unsigned char c=s[i];
            if (c=='\\') out+="\\\\";
            else if (c<32 || string_view("\"'&()+/:;<>{}").find(c)!=string_view::npos) {
                char code[8];
                std::snprintf(code,sizeof code,"\\%x",unsigned(c));
                out+=code;
                if (i+1==s.size() || hex(s[i+1]) || space(s[i+1])) out+=' ';
            } else out+=char(c);
        }
        return out;
    }
    static string html(string_view s, bool unquoted) {
        if (unquoted && s.empty()) return "ZgotmplZ";
        string out;
        for (unsigned char c : s) {
            switch (c) {
            case '<': out+="&lt;"; break;
            case '>': out+="&gt;"; break;
            case '"': out+="&#34;"; break;
            case '\'': out+="&#39;"; break;
            case '&': out+="&amp;"; break;
            case '+': out+="&#43;"; break;
            case 0: out+="\xef\xbf\xbd"; break;
            default:
                if (unquoted && (space(c) || c=='=' || c==96 || c=='\v')) out+="&#"+std::to_string(c)+";";
                else out+=char(c);
            }
        }
        return out;
    }
    string format(const V& v) const {
        if (mode==Skip) return "";
        string value;
        display(value,v,mode==JS);
        switch (mode) {
        case Name:
            value=asciiLower(value);
            if (value.empty() || attribute(value)!=Text || value=="xmlns" || value=="srcdoc" ||
                !std::all_of(value.begin(),value.end(),[](char c){return ident(c) && c!='_';})) return "ZgotmplZ";
            break;
        case JS:
            if (v.kind==Int || v.kind==Bool || v.kind==None) value=" "+value+" ";
            break;
        case JSString: case JSTemplate: case JSRegexp: value=js(value,mode); break;
        case CSS: case CSSString: value=css(value,mode==CSSString); break;
        case URL: case Path: case Query: value=url(value,mode); break;
        case Srcset: value=srcset(value); break;
        default: break;
        }
        if (mode==Text || delimiter) return html(value,delimiter==' ');
        return value;
    }
};
