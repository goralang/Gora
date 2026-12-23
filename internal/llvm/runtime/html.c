// Contexts are advanced only by trusted literal spans. Validate both sides
// of a conditional and require a range body to return to its initial state.
enum Mode { TEXT, NAME, URL, PATH, QUERY, SRCSET, JS, JS_STRING, JS_TEMPLATE,
            JS_REGEXP, CSS, CSS_STRING, SKIP };
enum Phase { DATA, TAG, AFTER_NAME, BEFORE_VALUE, VALUE, RAW, COMMENT };
typedef struct {
    int phase, element, attr, language, mode, delim;
    int quote, escape, regexp, charset, comment;
} Context;
typedef struct { const Byte *p; I n; } Span;
static int member(int c,const char *s) {
    while (*s) if (*s++==c) return 1;
    return 0;
}
static int space(int c) { return member(c," \t\n\f\r"); }
static int ascii(int c) { return c>='A' && c<='Z' ? c+32 : c; }
static int alpha(int c) { return ascii(c)>='a' && ascii(c)<='z'; }
static int ident(int c) { return c=='_' || alpha(c) || (c>='0' && c<='9'); }
static int prefix(Span s,const char *word) {
    for (I i=0;word[i];++i) if (i>=s.n || ascii(s.p[i])!=word[i]) return 0;
    return 1;
}
static int equals(Span s,const char *word) { return length(word)==s.n && prefix(s,word); }
static Span tail(Span s,I i) { return (Span){s.p+i,s.n-i}; }
static int attribute(Span s) {
    if (prefix(s,"data-")) s=tail(s,5);
    else for (I i=0;i<s.n;++i) if (s.p[i]==':') {
        if (i==5 && prefix(s,"xmlns")) return URL;
        s=tail(s,i+1); break;
    }
    if (prefix(s,"on")) return JS;
    if (equals(s,"style")) return CSS;
    if (equals(s,"srcset")) return SRCSET;
    static const char *names[]={"href","action","formaction","background","cite","classid",
        "codebase","data","icon","longdesc","manifest","poster","profile","usemap","xmlns","archive",0};
    for (int i=0;names[i];i++) if (equals(s,names[i])) return URL;
    for (I i=0;i<s.n;++i) {
        Span t=tail(s,i);
        if (prefix(t,"src") || prefix(t,"uri") || prefix(t,"url")) return URL;
    }
    return TEXT;
}
static int allowed(Span s) {
    for (I i=0;i<s.n && s.p[i]!='/';++i) if (s.p[i]==':') {
        s.n=i;
        return equals(s,"https") || equals(s,"http") || equals(s,"mailto");
    }
    return 1;
}
static const char digits[]="0123456789abcdef";
static void url(Node *out,Span s,int mode) {
    if (mode==URL && !allowed(s)) { write_text(out,"#ZgotmplZ"); return; }
    for (I i=0;i<s.n;++i) {
        int c=s.p[i];
        if (ident(c) || member(c,"-.~") || (mode!=QUERY && (member(c,"!#$&*+,/:;=?@[]") ||
            (c=='%' && i+2<s.n && hex_digit(s.p[i+1])>=0 && hex_digit(s.p[i+2])>=0)))) byte(out,c);
        else { byte(out,'%'); byte(out,digits[c>>4]); byte(out,digits[c&15]); }
    }
}
static void srcset(Node *out,Span s) {
    for (I pos=0;pos<s.n;) {
        I end=pos,a=pos;
        while (end<s.n && s.p[end]!=',') ++end;
        while (a<end && space(s.p[a])) ++a;
        I b=a;
        while (b<end && !space(s.p[b])) ++b;
        Span path={s.p+a,b-a};
        int safe=allowed(path);
        for (I i=b;i<end;i++) if (!space(s.p[i]) && (!ident(s.p[i]) || s.p[i]=='_')) safe=0;
        if (safe) {
            add(out,s.p+pos,a-pos); url(out,path,PATH); add(out,s.p+b,end-b);
        } else write_text(out,"#ZgotmplZ");
        if (end<s.n) byte(out,',');
        pos=end+1;
    }
}
static void js_string(Node *out,Span s,int mode) {
    if (mode==JS_REGEXP && !s.n) write_text(out,"(?:)");
    for (I i=0;i<s.n;++i) {
        int c=s.p[i];
        if (c==226 && i+2<s.n && s.p[i+1]==128 && (s.p[i+2]==168 || s.p[i+2]==169)) {
            write_text(out,s.p[i+2]==168 ? "\\u2028" : "\\u2029"); i+=2;
        } else if (c==10) write_text(out,"\\n");
        else if (c==13) write_text(out,"\\r");
        else if (c==9) write_text(out,"\\t");
        else if (c==8) write_text(out,"\\b");
        else if (c==12) write_text(out,"\\f");
        else if (c=='/' || c=='\\' || (mode==JS_REGEXP && member(c,"$()*-.?[]^{|}"))) {
            byte(out,'\\'); byte(out,c);
        } else if (c<32 || member(c,"<>&+'\"") || (c==96 && mode!=JS_REGEXP) ||
                   (mode==JS_TEMPLATE && member(c,"${}"))) {
            write_text(out,"\\u00"); byte(out,digits[c>>4]); byte(out,digits[c&15]);
        } else byte(out,c);
    }
}
static void css(Node *out,Span s,int quoted) {
    if (!quoted) {
        V tmp=fresh(STRING);
        int safe=1;
        for (I i=0;i<s.n;i++) {
            int c=s.p[i];
            if (member(c,"\"'()/<>;@[]\\`{}")) safe=0;
            if (ident(c) || c=='-') byte(node(tmp),c);
        }
        Span letters={node(tmp)->bytes,node(tmp)->len};
        for (I i=0;i<letters.n;i++) {
            Span t=tail(letters,i);
            if (prefix(t,"--") || prefix(t,"expression") || prefix(t,"mozbinding")) safe=0;
        }
        drop(tmp);
        if (safe) add(out,s.p,s.n); else write_text(out,"ZgotmplZ");
        return;
    }
    if (!allowed(s)) { write_text(out,"#ZgotmplZ"); return; }
    for (I i=0;i<s.n;i++) {
        int c=s.p[i];
        if (c=='\\') write_text(out,"\\\\");
        else if (c<32 || member(c,"\"'&()+/:;<>{}")) {
            byte(out,'\\');
            if (c>=16) byte(out,digits[c>>4]);
            byte(out,digits[c&15]);
            if (i+1==s.n || hex_digit(s.p[i+1])>=0 || space(s.p[i+1])) byte(out,' ');
        } else byte(out,c);
    }
}
static void markup(Node *out,Node *s,int unquoted) {
    if (unquoted && !s->len) write_text(out,"ZgotmplZ");
    for (I i=0;i<s->len;i++) {
        int c=s->bytes[i];
        switch (c) {
        case '<': write_text(out,"&lt;"); break;
        case '>': write_text(out,"&gt;"); break;
        case '"': write_text(out,"&#34;"); break;
        case '\'': write_text(out,"&#39;"); break;
        case '&': write_text(out,"&amp;"); break;
        case '+': write_text(out,"&#43;"); break;
        case 0: encode(out,0xfffd); break;
        default:
            if (unquoted && (space(c) || c=='=' || c==96 || c==11)) {
                write_text(out,"&#"); display(out,integer(c),0,0); byte(out,';');
            } else byte(out,c);
        }
    }
}
static void format(Node *out,V v,int mode,int delim) {
    if (mode==SKIP || out->overflow) return;
    V temp=fresh(STRING), encoded=fresh(STRING);
    Node *raw=node(temp), *dest=node(encoded);
    raw->bounded=dest->bounded=1;
    display(raw,v,mode==JS,0);
    Span s={raw->bytes,raw->len};
    switch (mode) {
    case NAME: {
        int safe=s.n && attribute(s)==TEXT && !equals(s,"srcdoc");
        for (I i=0;i<s.n;i++) if (!ident(s.p[i]) || s.p[i]=='_') safe=0;
        if (safe) for (I i=0;i<s.n;i++) byte(dest,ascii(s.p[i]));
        else write_text(dest,"ZgotmplZ");
        break;
    }
    case JS:
        if (v.tag!=STRING) byte(dest,' ');
        add(dest,s.p,s.n);
        if (v.tag!=STRING) byte(dest,' ');
        break;
    case JS_STRING: case JS_TEMPLATE: case JS_REGEXP: js_string(dest,s,mode); break;
    case CSS: case CSS_STRING: css(dest,s,mode==CSS_STRING); break;
    case URL: case PATH: case QUERY: url(dest,s,mode); break;
    case SRCSET: srcset(dest,s); break;
    default: dest=raw;
    }
    if (dest->overflow || raw->overflow) out->overflow=1;
    else if (mode==TEXT || delim) markup(out,dest,delim==' ');
    else add(out,dest->bytes,dest->len);
    drop(temp); drop(encoded);
}

static void enter_mode(Context *ctx,int mode,int delim) {
    ctx->language=ctx->mode=mode;
    ctx->delim=delim;
    ctx->quote=ctx->escape=ctx->charset=ctx->comment=0;
    ctx->regexp=1;
}
static void url_char(Context *ctx,int c) {
    if (ctx->mode>=URL && ctx->mode<=QUERY) {
        if (c=='?' || c=='#') ctx->mode=QUERY;
        else if (ctx->mode==URL && !space(c)) ctx->mode=PATH;
    }
}
static int advance_html(Context *ctx,Span s,Node *out) {
    static const char *raw[]={"","script","style","title","textarea"};
    for (I i=0;i<s.n;) {
        int c=s.p[i];
        Span t=tail(s,i);
        if (ctx->phase==COMMENT) {
            if (prefix(t,"-->")) { i+=3; ctx->phase=DATA; }
            else ++i;
            continue;
        }
        if (ctx->phase==RAW && prefix(t,"</")) {
            const char *tag=raw[ctx->element];
            I n=length(tag)+2;
            if (t.n>n && prefix(tail(t,2),tag) && (space(t.p[n]) || member(t.p[n],">/"))) {
                if (ctx->quote || ctx->comment) return 0;
                *ctx=(Context){0};
            }
        }
        if (ctx->phase==DATA || (ctx->phase==RAW && ctx->language==TEXT)) {
            if (c=='<') {
                if (ctx->phase==DATA && prefix(t,"<!--")) { i+=4; ctx->phase=COMMENT; continue; }
                int closing=prefix(t,"</");
                I start=i+1+closing;
                if (ctx->phase==DATA && start<s.n && alpha(s.p[start])) {
                    I end=start+1;
                    while (end<s.n && (ident(s.p[end]) || member(s.p[end],"-:"))) ++end;
                    Span tag={s.p+start,end-start};
                    if (!closing) for (int j=1;j<=4;++j) if (equals(tag,raw[j])) ctx->element=j;
                    if (out) add(out,s.p+i,end-i);
                    ctx->phase=TAG; i=end; continue;
                }
                if (!prefix(t,"<!doctype")) {
                    if (out) write_text(out,"&lt;");
                    ++i; continue;
                }
            }
        } else if (ctx->phase==TAG || ctx->phase==AFTER_NAME) {
            if (c=='>') {
                if (ctx->element) {
                    ctx->phase=RAW; ctx->attr=0;
                    enter_mode(ctx,ctx->element==1 ? JS : ctx->element==2 ? CSS : TEXT,0);
                } else *ctx=(Context){0};
            } else if (ctx->phase==AFTER_NAME && c=='=') ctx->phase=BEFORE_VALUE;
            else if (!space(c) && c!='/') {
                I end=i;
                while (end<s.n && !space(s.p[end]) && !member(s.p[end],"=>/'\"<")) ++end;
                if (end==i) return 0;
                ctx->attr=attribute((Span){s.p+i,end-i});
                ctx->phase=AFTER_NAME;
                if (out) add(out,s.p+i,end-i);
                i=end; continue;
            }
        } else if (ctx->phase==BEFORE_VALUE) {
            if (!space(c)) {
                ctx->phase=VALUE;
                enter_mode(ctx,ctx->attr,member(c,"'\"") ? c : ' ');
                if (ctx->delim==' ') continue;
            }
        } else if (ctx->phase==VALUE && (c==ctx->delim || (ctx->delim==' ' && (space(c) || c=='>')))) {
            if (ctx->delim!=' ') { if (out) byte(out,c); ++i; }
            ctx->phase=TAG; ctx->attr=0;
            enter_mode(ctx,TEXT,0); continue;
        } else if (ctx->language==JS || ctx->language==CSS) {
            if (ctx->comment) {
                if (ctx->comment==1 && (c==10 || c==13)) ctx->comment=0;
                else if (ctx->comment==2 && prefix(t,"*/")) {
                    ctx->comment=0; i+=2;
                    if (out) byte(out,' ');
                    continue;
                } else { ++i; continue; }
            }
            if (ctx->escape) ctx->escape=0;
            else if (ctx->quote) {
                if (c=='\\') ctx->escape=1;
                else if (ctx->quote=='/' && c=='[') ctx->charset=1;
                else if (ctx->quote=='/' && c==']') ctx->charset=0;
                else if (!ctx->charset && (c==ctx->quote || (ctx->quote==')' && space(c)))) {
                    ctx->quote=0; ctx->mode=ctx->language; ctx->regexp=0;
                } else url_char(ctx,c);
            } else if (prefix(t,"/*") || prefix(t,"//")) {
                ctx->comment=t.p[1]=='/' ? 1 : 2; i+=2; continue;
            } else if (ctx->language==CSS && prefix(t,"url(")) {
                I start=i;
                i+=4;
                while (i<s.n && space(s.p[i])) ++i;
                ctx->quote=')';
                if (i<s.n && member(s.p[i],"\"'")) ctx->quote=s.p[i++];
                if (out) add(out,s.p+start,i-start);
                ctx->mode=URL; continue;
            } else if (member(c,"\"'") || (ctx->language==JS && (c==96 || (c=='/' && ctx->regexp)))) {
                ctx->quote=c;
                ctx->mode=ctx->language==CSS ? CSS_STRING : c=='/' ? JS_REGEXP : c==96 ? JS_TEMPLATE : JS_STRING;
            } else if (!space(c)) ctx->regexp=member(c,"=([!,?:;{&|+-*%^~<>");
        } else url_char(ctx,c);
        if (out) byte(out,c);
        ++i;
    }
    return 1;
}
static int action(Context *ctx) {
    if (ctx->escape || ctx->charset) return -1;
    if (ctx->phase==COMMENT || ctx->comment) return SKIP;
    if (ctx->phase==TAG || ctx->phase==AFTER_NAME) {
        ctx->phase=AFTER_NAME; ctx->attr=0;
        return NAME;
    }
    if (ctx->phase==BEFORE_VALUE) {
        enter_mode(ctx,ctx->attr,' ');
        ctx->phase=VALUE;
    }
    if (ctx->mode==JS) ctx->regexp=0;
    return ctx->mode;
}
typedef struct { Node *src,*fields,*out; I pos,work; } Page;
enum Stop { BAD, END, ELSE, FINISH };
static int render(Page *p,Context *ctx,int depth,int enabled,V *item,int in_list) {
    Node *s=p->src;
    while (p->pos<s->len) {
        if (p->out->overflow || --p->work<0) return BAD;
        I start=p->pos;
        while (p->pos<s->len && !(s->bytes[p->pos]=='{' && p->pos+1<s->len && s->bytes[p->pos+1]=='{')) ++p->pos;
        if (!advance_html(ctx,(Span){s->bytes+start,p->pos-start},enabled ? p->out : 0)) return BAD;
        if (p->pos==s->len) break;
        p->pos+=2;
        start=p->pos;
        while (p->pos+1<s->len && !(s->bytes[p->pos]=='}' && s->bytes[p->pos+1]=='}')) ++p->pos;
        if (p->pos+1>=s->len) return BAD;
        Span expr={s->bytes+start,p->pos-start};
        p->pos+=2;
        if (expr.n==4 && !memcmp(expr.p,"else",4)) return ELSE;
        if (expr.n==3 && !memcmp(expr.p,"end",3)) return END;
        int range=expr.n>=6 && !memcmp(expr.p,"range ",6);
        int cond=expr.n>=3 && !memcmp(expr.p,"if ",3);
        if (cond || range) expr=tail(expr,cond ? 3 : 6);
        int root=expr.n && expr.p[0]=='$';
        if (root) expr=tail(expr,1);
        if (!expr.n || expr.p[0]!='.') return BAD;
        expr=tail(expr,1);
        V v;
        if (expr.n) {
            if (item && !root) return BAD;
            for (I i=0;i<expr.n;i++) if (!ident(expr.p[i])) return BAD;
            Node key={.bytes=(Byte *)expr.p,.len=expr.n};
            I index=lookup(p->fields,&key);
            if (index<0) return BAD;
            v=p->fields->items[index];
        } else {
            if (!item || root) return BAD;
            v=*item;
        }
        if (!range && !cond) {
            int mode=action(ctx);
            if (mode<0 || !scalar_field(v)) return BAD;
            if (enabled) format(p->out,v,mode,ctx->delim);
            continue;
        }
        if (range ? in_list || v.tag!=ARRAY : v.tag!=BOOL) return BAD;
        I n=range ? node(v)->len : v.bits;
        if (depth>=32 || n>p->work) { p->work=-1; return BAD; }
        Context first=*ctx,other=*ctx;
        I body=p->pos;
        int stop;
        V empty=boolean_value(0);
        for (I i=0;;++i) {
            V *entry=range ? (n ? &node(v)->items[i] : &empty) : item;
            if (entry && !scalar_field(*entry)) return BAD;
            p->pos=body;
            first=*ctx;
            stop=render(p,&first,depth+1,enabled && n,entry,in_list || range);
            if (stop==BAD || stop==FINISH || (range && memcmp(ctx,&first,sizeof(Context)))) return BAD;
            if (!range || i+1>=n) break;
        }
        if (stop==ELSE) stop=render(p,&other,depth+1,enabled && !n,item,in_list || range);
        if (stop!=END || memcmp(&first,&other,sizeof(Context))) return BAD;
        *ctx=first;
    }
    return FINISH;
}
API V data_render_html(V pattern,V fields) {
    V r;
    if (pattern.tag!=STRING || fields.tag!=DICT) r=error("invalid template input");
    else {
        Node *s=node(pattern);
        Node mark={.bytes=(Byte *)"{{",.len=2};
        if (find(s,&mark,0)<0) r=ok(retain(pattern));
        else {
            V body=fresh(STRING);
            node(body)->bounded=1;
            Page p={s,node(fields),node(body),0,1000000};
            Context ctx={0};
            if (render(&p,&ctx,0,1,0,0)==FINISH && ctx.phase==DATA && !p.out->overflow) r=ok(body);
            else {
                if (shared && (p.out->overflow || p.work<0))
                    fault("[R004] ","resource limit exceeded: template rendering");
                r=error(p.out->overflow ? "rendered HTML too large" : "invalid template");
                drop(body);
            }
        }
    }
    drop(pattern); drop(fields);
    return r;
}
