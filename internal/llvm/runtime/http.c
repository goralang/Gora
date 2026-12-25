// One HTTP/1.x request per connection. All framing lines, including
// trailers and chunk extensions, draw from the same 64 KiB allowance.
#define JSON_TYPE "application/json; charset=utf-8"
#define HTML_TYPE "text/html; charset=utf-8"
#define TEXT_TYPE "text/plain; charset=utf-8"
static int write_all(Request *r,const void *data,I n,I end) {
    const Byte *p=data;
    while (n>0) {
        I left=end-os_time();
        if (left<=0) break;
        int sent=os_send(r->fd,p,n>65536?65536:n,(int)left);
        if (sent==-2) continue; // interrupted by a shutdown signal
        if (sent<=0) {
            if (os_time()<end) return 0;
            break;
        }
        p+=sent;
        n-=sent;
    }
    if (!n) return 1;
    count_timeout(&stats.write_timeouts);
    return 0;
}
static void refill(Request *r) {
    r->pos=0;
    do {
        I left=r->start+10000-os_time();
        if (left<=0) reject(408);
        r->end=os_recv(r->fd,r->buf,sizeof r->buf,(int)left);
    } while (r->end==-2);
    if (os_time()-r->start>=10000) reject(408);
    if (r->end<=0) reject(400);
}
static char *terminated(Node *n) {
    byte(n,0);
    --n->len;
    return (char *)n->bytes;
}
static char *read_line(Request *r) {
    Node *s=node(fresh(STRING));
    for (;;) {
        if (r->pos==r->end) refill(r);
        int c=r->buf[r->pos++];
        if (--r->overhead<0) reject(431);
        if (c=='\n') {
            expect(s->len && s->bytes[s->len-1]=='\r');
            --s->len;
            return terminated(s);
        }
        expect(c && (!s->len || s->bytes[s->len-1]!='\r'));
        byte(s,c);
    }
}
static char *cut(char *s,char delim) {
    while (*s && *s!=delim) ++s;
    if (!*s) return 0;
    *s=0;
    return s+1;
}
static char *ows(char *s) {
    while (*s==' ' || *s=='\t') ++s;
    I n=length(s);
    while (n && (s[n-1]==' ' || s[n-1]=='\t')) s[--n]=0;
    return s;
}
static void token(char *s) {
    expect(*s!=0);
    for (;*s;++s) expect(ident(*s) || member(*s,"!#$%&'*+-.^_`|~"));
}
static int numeral(const char *s,int base,I *out) {
    if (!*s) return 0;
    I n=0;
    for (;*s;++s) {
        int digit=hex_digit(*s);
        if (digit<0 || digit>=base || n>(9223372036854775807LL-digit)/base) return 0;
        n=n*base+digit;
    }
    *out=n;
    return 1;
}
static int insensitive(const char *s,const char *key) {
    return equals((Span){(const Byte *)s,length(s)},key);
}
static void once(const char **field,const char *value) {
    expect(!*field);
    *field=value;
}
static void header(Headers *h,char *key,int trailer) {
    char *value=cut(key,':');
    expect(value!=0);
    token(key);
    value=ows(value);
    for (Byte *p=(Byte *)value;*p;++p) expect((*p>=32 && *p!=127) || *p=='\t');
    if (insensitive(key,"host")) {
        expect(!trailer && *value);
        for (char *p=value;*p;++p) expect(!member(*p," \t,/@\\"));
        once(&h->host,value);
    } else if (insensitive(key,"content-length")) {
        expect(!trailer);
        once(&h->size,value);
    } else if (insensitive(key,"transfer-encoding")) {
        expect(!trailer);
        once(&h->encoding,value);
    } else if (!trailer) {
        if (insensitive(key,"expect")) {
            if (h->expect) reject(417);
            h->expect=value;
        } else if (insensitive(key,"origin")) h->origin=h->origin?"":value;
        else if (insensitive(key,"access-control-request-method")) h->method=h->method?"":value;
        else if (insensitive(key,"access-control-request-headers")) {
            do {
                char *next=cut(value,',');
                if (!insensitive(ows(value),"content-type")) h->headers="";
                else if (!h->headers) h->headers="Content-Type";
                value=next;
            } while (value);
        } else if (insensitive(key,"range")) h->range=h->range?"":value;
        else if (insensitive(key,"if-range")) h->if_range=1;
    }
}
static void headers(Request *r,int trailer) {
    for (;;) {
        char *s=read_line(r);
        if (!*s) return;
        header(&r->headers,s,trailer);
    }
}
static V segments(const char *s) {
    V parts=array(0);
    if (same(s,"/") || (same(s,"/{$}") && !current)) return parts;
    while (*s) {
        ++s;
        V part=fresh(STRING);
        Node *n=node(part);
        while (*s && *s!='/') {
            if (*s=='%') {
                int a=hex_digit(s[1]),b=s[1]?hex_digit(s[2]):-1;
                expect(a>=0 && b>=0);
                byte(n,a*16+b);
                s+=3;
            } else byte(n,*s++);
        }
        expect(valid(n));
        insert(node(parts),part);
    }
    return parts;
}
// Normalize literal separators before decoding. An escaped slash never
// becomes a component boundary or a second leading slash in Location.
static char *normalize(char *s,int slash) {
    Node *out=node(fresh(STRING));
    I i=1;
    while (s[i] && s[i]!='?') {
        I begin=i;
        while (s[i] && s[i]!='/' && s[i]!='?') ++i;
        I n=i-begin;
        if (n==2 && s[begin]=='.' && s[begin+1]=='.') {
            while (out->len && out->bytes[--out->len]!='/') {}
        } else if (n && !(n==1 && s[begin]=='.')) {
            byte(out,'/');
            add(out,s+begin,n);
        }
        if (s[i]=='/') ++i;
    }
    if (!out->len || slash || s[i-1]=='/') byte(out,'/');
    write_text(out,s+i);
    char *path=terminated(out);
    return same(path,s)?0:path;
}
static void parse(Request *r) {
    r->method=read_line(r);
    r->target=cut(r->method,' ');
    token(r->method);
    expect(r->target && r->target[0]=='/');
    char *version=cut(r->target,' ');
    expect(version!=0);
    for (Byte *p=(Byte *)r->target;*p;++p) expect(*p>32 && *p!=127 && *p!='#' && *p!='\\');
    int http11=same(version,"HTTP/1.1");
    if (!http11 && !same(version,"HTTP/1.0")) reject(505);
    char *query=cut(r->target,'?');
    r->path=segments(r->target);
    if (query) query[-1]='?';
    r->redirect=normalize(r->target,0);
    headers(r,0);
    Headers *h=&r->headers;
    expect(!http11 || h->host);
    if (h->encoding) {
        expect(http11 && !h->size && insensitive(h->encoding,"chunked"));
        r->chunked=1;
    }
    if (h->size) expect(numeral(h->size,10,&r->content));
    if (h->expect) {
        if (!http11 || !insensitive(h->expect,"100-continue")) reject(417);
        r->continued=r->chunked || r->content;
    }
}
static void read_bytes_http(Request *r,Node *raw,I n) {
    if (n>(1<<20)-raw->len) reject(413);
    while (n) {
        if (r->pos==r->end) refill(r);
        int k=r->end-r->pos;
        if (k>n) k=n;
        add(raw,r->buf+r->pos,k);
        n-=k;
        r->pos+=k;
    }
}
// Borrow the request's original bytes. Both JSON views are lazy, but the
// framing, 100 Continue handshake and UTF-8 check run only once.
static V body_bytes(Request *r) {
    check(r && !actor);
    if (r->raw_body.tag) return r->raw_body;
    r->reading=1;
    if (r->content>1<<20) reject(413);
    if (r->continued && !write_all(r,"HTTP/1.1 100 Continue\r\n\r\n",25,r->start+10000))
        reject(-1);
    r->raw_body=fresh(BYTES);
    Node *raw=node(r->raw_body);
    if (!r->chunked) read_bytes_http(r,raw,r->content);
    else {
        for (;;) {
            char *s=read_line(r);
            for (Byte *p=(Byte *)s;*p;++p) expect(*p>=32 && *p!=127);
            cut(s,';');
            I n;
            expect(numeral(s,16,&n));
            if (!n) break;
            read_bytes_http(r,raw,n);
            expect(!*read_line(r));
        }
        headers(r,1);
    }
    shared->input_size=raw->len;
    if (valid(raw)) r->raw_body.tag=STRING;
    return r->raw_body;
}
static V read_body(void) {
    Request *r=current;
    V bytes=body_bytes(r);
    if (r->body.tag) return retain(r->body);
    Node *raw=node(bytes);
    expect(raw->len && bytes.tag==STRING);
    Decoder d={raw->bytes,raw->bytes+raw->len};
    r->body=json_value(&d,0);
    spaces(&d);
    expect(!d.bad && r->body.tag==INPUT && d.p==d.end);
    return retain(r->body);
}

// A strict result (including err or ok(none)) is independent of the legacy
// object, which has already discarded duplicate keys and retained raw numbers.
API V json_request(V req) {
    Request *r=current;
    require_tag(req,REQUEST);
    check(r && req.bits==r->params.bits);
    drop(req);
    V bytes=body_bytes(r);
    if (!r->strict_body.tag)
        r->strict_body=bytes.tag==STRING ? json_decode(retain(bytes)) : error("invalid UTF-8");
    return retain(r->strict_body);
}
