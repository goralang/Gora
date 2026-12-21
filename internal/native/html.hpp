// Analyze both arms before rendering. Only trusted literal spans can change
// an HTML, JavaScript or CSS context. A branch must rejoin unambiguously.
struct Html : Escape {
    struct Context : Escape {
        enum State { Data, Tag, AfterName, BeforeValue, Value, Raw, Comment } state = Data;
        string element, attr;
        Mode language = Text;
        char literal = 0;
        bool escape = false, regexp = true, charset = false;
        int comment = 0;
        bool same(const Context& b) const {
            return state==b.state && element==b.element && attr==b.attr &&
                delimiter==b.delimiter && language==b.language && mode==b.mode &&
                literal==b.literal && escape==b.escape && charset==b.charset && comment==b.comment;
        }
        void enter(Mode kind, char quote) {
            delimiter = quote;
            language = mode = kind;
            literal = 0;
            escape = charset = false;
            comment = 0;
            regexp = true;
        }
        bool urlPart() const { return mode==URL || mode==Path || mode==Query; }
        void urlChar(char c) {
            if (c=='?' || c=='#') mode=Query;
            else if (mode==URL && !space(c)) mode=Path;
        }
        Escape action() {
            require(!escape && !charset);
            if (state==Comment || comment) return {Skip};
            if (state==Tag || state==AfterName) {
                state=AfterName;
                attr.clear();
                return {Name};
            }
            if (state==BeforeValue) {
                enter(attribute(attr),' ');
                state=Value;
            }
            if (mode==JS) regexp=false;
            return {mode,delimiter};
        }
        void endTag() {
            attr.clear();
            if (element=="script" || element=="style" || element=="title" || element=="textarea") {
                state=Raw;
                enter(element=="script" ? JS : element=="style" ? CSS : Text,0);
            } else *this=Context{};
        }
        // Process a literal span once, dropping comments from templated
        // pages. Literal-only pages bypass this parser and retain all bytes.
        string advance(string_view input) {
            string out;
            auto lower=asciiLower(input);
            for (size_t i=0; i<input.size();) {
                char c=input[i];
                string_view tail=string_view(lower).substr(i);
                if (state==Comment) {
                    auto end=tail.find("-->");
                    if (end==string_view::npos) break;
                    i+=end+3;
                    state=Data;
                    continue;
                }
                if (state==Raw && tail.substr(0,2)=="</" &&
                    tail.substr(2,element.size())==element && tail.size()>2+element.size() &&
                    (tail[2+element.size()]=='>' || space(tail[2+element.size()]) || tail[2+element.size()]=='/')) {
                    require(!literal && !comment);
                    *this=Context{};
                }
                if (state==Data || (state==Raw && language==Text)) {
                    if (c=='<') {
                        if (state==Data && tail.substr(0,4)=="<!--") { i+=4; state=Comment; continue; }
                        size_t start=i+1;
                        bool closing=start<input.size() && input[start]=='/';
                        if (closing) ++start;
                        if (state==Data && start<input.size() && alpha(input[start])) {
                            size_t end=start+1;
                            while (end<input.size() && (ident(input[end]) || input[end]=='-' || input[end]==':')) ++end;
                            if (!closing) element=lower.substr(start,end-start);
                            out+=input.substr(i,end-i);
                            i=end;
                            state=Tag;
                            continue;
                        }
                        if (tail.substr(0,9)!="<!doctype") { out+="&lt;"; ++i; continue; }
                    }
                } else if (state==Tag || state==AfterName) {
                    if (c=='>') endTag();
                    else if (state==AfterName && c=='=') state=BeforeValue;
                    else if (!space(c) && c!='/') {
                        size_t end=i;
                        while (end<input.size() && !space(input[end]) &&
                               string_view("=>/'\"<").find(input[end])==string_view::npos) ++end;
                        require(end>i);
                        attr=lower.substr(i,end-i);
                        state=AfterName;
                        out+=input.substr(i,end-i);
                        i=end;
                        continue;
                    }
                } else if (state==BeforeValue) {
                    if (!space(c)) {
                        bool q=c=='"' || c=='\'';
                        enter(attribute(attr),q ? c : ' ');
                        state=Value;
                        if (!q) continue;
                    }
                } else if (state==Value && (c==delimiter || (delimiter==' ' && (space(c) || c=='>')))) {
                    if (delimiter!=' ') { out+=c; ++i; }
                    state=Tag;
                    attr.clear();
                    enter(Text,0);
                    continue;
                } else if (language==JS || language==CSS) {
                    if (comment) {
                        if (comment==1 && (c=='\n' || c=='\r')) comment=0;
                        else if (comment==2 && tail.substr(0,2)=="*/") {
                            comment=0; i+=2; out+=' '; continue;
                        } else { ++i; continue; }
                    }
                    if (escape) escape=false;
                    else if (literal) {
                        if (c=='\\') escape=true;
                        else if (literal=='/' && c=='[') charset=true;
                        else if (literal=='/' && c==']') charset=false;
                        else if (!charset && (c==literal || (literal==')' && space(c)))) {
                            literal=0; mode=language; regexp=false;
                        } else if (urlPart()) urlChar(c);
                    } else if (tail.substr(0,2)=="/*" || tail.substr(0,2)=="//") {
                        comment=tail[1]=='/' ? 1 : 2;
                        i+=2; continue;
                    } else if (language==CSS && tail.substr(0,4)=="url(") {
                        size_t start=i;
                        i+=4;
                        while (i<input.size() && space(input[i])) ++i;
                        literal=')';
                        if (i<input.size() && (input[i]=='"' || input[i]=='\'')) literal=input[i++];
                        out+=input.substr(start,i-start);
                        mode=URL;
                        continue;
                    } else if (c=='"' || c=='\'' || (language==JS && (c==96 || (c=='/' && regexp)))) {
                        literal=c;
                        mode=language==CSS ? CSSString : c=='/' ? JSRegexp : c==96 ? JSTemplate : JSString;
                    } else if (!space(c)) regexp=string_view("=([!,?:;{&|+-*%^~<>").find(c)!=string_view::npos;
                } else if (urlPart()) urlChar(c);
                out+=c;
                ++i;
            }
            return out;
        }
    };
    struct Token {
        string text, key;
        Escape encoding;
        bool root=false, range=false, block=false, action=false;
        size_t alternate=0, end=0;
    };
    const V& fields;
    std::vector<Token> tokens;
    string output;
    size_t work=1000000;
    bool overflow=false;
    explicit Html(const V& v):fields(v) {}

    void parse(string_view s) {
        struct Block { size_t index; Context start, branch; };
        std::vector<Block> stack;
        Context ctx;
        const List* items=nullptr;
        bool inList=false;
        size_t pos=0;
        while (pos<s.size()) {
            auto at=s.find("{{",pos);
            if (at!=pos) tokens.push_back({ctx.advance(s.substr(pos,at-pos))});
            if (at==string_view::npos) break;
            auto close=s.find("}}",at+2);
            require(close!=string_view::npos && tokens.size()<1000000);
            auto expr=s.substr(at+2,close-at-2);
            pos=close+2;
            Token t{};
            t.action=true;
            if (expr=="else" || expr=="end") {
                require(!stack.empty());
                auto& frame=stack.back();
                auto& opener=tokens[frame.index];
                if (opener.range) items=nullptr;
                if (expr=="else") {
                    require(!opener.alternate);
                    if (opener.range) require(ctx.same(frame.start));
                    opener.alternate=tokens.size();
                    frame.branch=ctx;
                    ctx=frame.start;
                } else {
                    require(ctx.same(opener.alternate ? frame.branch : frame.start));
                    if (!opener.alternate) opener.alternate=tokens.size();
                    opener.end=tokens.size();
                    if (opener.range) inList=false;
                    stack.pop_back();
                }
            } else {
                t.range=expr.substr(0,6)=="range ";
                t.block=t.range || expr.substr(0,3)=="if ";
                if (t.block) {
                    require(stack.size()<32);
                    stack.push_back({tokens.size(),ctx,{}});
                    expr.remove_prefix(t.range ? 6 : 3);
                } else t.encoding=ctx.action();
                t.root=expr.substr(0,1)=="$";
                if (t.root) expr.remove_prefix(1);
                require(expr.substr(0,1)==".");
                expr.remove_prefix(1);
                require(std::all_of(expr.begin(),expr.end(),ident));
                t.key=string(expr);
                if (items) charge(work,items->size());
                if (t.range) {
                    require(!inList && !expr.empty());
                    inList=true;
                    items=&list(lookup(fields,t.key,true));
                    charge(work,items->size());
                    for (const auto& x : *items) require(x.kind<=String);
                } else if (expr.empty()) {
                    require(items && !t.root);
                    if (t.block) for (const auto& x : *items) require(x.kind==Bool);
                } else {
                    require(!items || t.root);
                    V v=lookup(fields,t.key,true);
                    require(t.block ? v.kind==Bool : v.kind<=String);
                }
            }
            tokens.push_back(std::move(t));
        }
        require(stack.empty() && ctx.state==Context::Data);
    }
    void write(string_view text) {
        if (text.size()>limit-output.size()) { overflow=true; throw Failure{}; }
        output+=text;
    }
    void render(size_t first, size_t end, const V* item) {
        for (size_t i=first; i<end; ++i) {
            const auto& t=tokens[i];
            if (!t.action) { write(t.text); continue; }
            V v=item && !t.root ? *item : lookup(fields,t.key,true);
            if (!t.block) write(t.encoding.format(v));
            else {
                if (t.range && !list(v).empty()) {
                    for (const auto& x : list(v)) render(i+1,t.alternate,&x);
                } else if (!t.range && truth(v)) render(i+1,t.alternate,item);
                else if (t.alternate<t.end) render(t.alternate+1,t.end,item);
                i=t.end;
            }
        }
    }
};
static V renderHTML(const List& a) {
    if (a[0].kind!=String || a[1].kind!=Dict) return error("invalid template input");
    if (asText(a[0]).find("{{")==string::npos) return result(true,a[0]);
    Html html(a[1]);
    try {
        html.parse(asText(a[0]));
        html.render(0,html.tokens.size(),nullptr);
        return result(true,str(std::move(html.output)));
    } catch (Failure&) {
        return error(html.overflow ? "rendered HTML too large" : "invalid template");
    }
}
