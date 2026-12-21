// Register routes and immutable embedded files before starting the listener.
// An HTTP path is matched against this snapshot, never the local filesystem.
typedef struct Route Route;
struct Route {
    Route *next;
    V parts,files;
    int post,score,concurrent;
    void (*handler)(void);
};
static Route *routes;
static Node *origins;
API void allow_origin(const char *name) {
    if (!origins) origins=node(dict_new());
    set_key(origins,name_of(name),boolean_value(1));
}
API void route(const char *pattern,void *fn,I concurrent) {
    Route *p=scratch(sizeof(Route));
    *p=(Route){.next=routes,.handler=fn,.post=pattern[0]=='P',.concurrent=concurrent};
    routes=p;
    p->parts=segments(pattern+(p->post?5:4));
    Node *parts=node(p->parts);
    if (!fn) {
        check(parts->len>0);
        drop(parts->items[--parts->len]);
        p->files=dict_new();
    } else p->score=1;
    for (I i=0;i<parts->len;++i) {
        Node *s=node(parts->items[i]);
        if (s->len && s->bytes[0]!='{') ++p->score;
    }
}
API void asset(const char *name,const char *data) {
    V value=fresh(STRING);
    unsigned buffer=0,bits=0;
    for (;*data && *data!='=';++data) {
        int c=*data;
        int digit=c>='a'?c-'a'+26:c>='A'?c-'A':c>='0'?c-'0'+52:c=='+'?62:63;
        buffer=buffer<<6 | digit;
        bits+=6;
        if (bits>=8) {
            bits-=8;
            byte(node(value),buffer>>bits);
        }
    }
    set_key(node(routes->files),name_of(name),value);
}
static const char *media_type(Node *name) {
    static const char *types[][2]={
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
    I i=name->len;
    while (i && name->bytes[i-1]!='.') --i;
    if (i) for (U j=0;j<sizeof types/sizeof *types;++j)
        if (equals((Span){name->bytes+i,name->len-i},types[j][0])) return types[j][1];
    return "application/octet-stream";
}
static void decimal(Node *out,I n) { display(out,integer(n),0,0); }
static void extra(const char *s) { write_text(current->extra,s); }
static void response(int status,const char *type,const void *body,I size) {
    current->reply=(Reply){status,type,body,size};
}
static void plain(int status,const char *s) { response(status,TEXT_TYPE,s,length(s)); }
static void missing(void) { plain(404,"404 page not found\n"); }
typedef struct { I lo,hi; } Interval;
static int intervals(char *s,I size,Interval *out) {
    if (length(s)<6 || memcmp(s,"bytes=",6)) return -1;
    s+=6;
    I sum=0;
    int n=0;
    while (s && *s) {
        char *next=cut(s,',');
        s=ows(s);
        char *right=cut(s,'-');
        if (!right) return -1;
        I lo=0,hi=size-1;
        if (!*s) {
            I suffix;
            if (!numeral(right,10,&suffix) || !suffix) return -1;
            if (suffix<size) lo=size-suffix;
        } else {
            if (!numeral(s,10,&lo)) return -1;
            if (*right && (!numeral(right,10,&hi) || hi<lo)) return -1;
            if (hi>=size) hi=size-1;
        }
        if (lo<size) {
            sum+=hi-lo+1;
            if (sum>size || n==64) return 0;
            out[n++]=(Interval){lo,hi};
        }
        s=next;
    }
    return n?n:-1;
}
static void content_range(Node *out,Interval span,I total) {
    write_text(out,"Content-Range: bytes ");
    decimal(out,span.lo); byte(out,'-'); decimal(out,span.hi);
    byte(out,'/'); decimal(out,total); write_text(out,"\r\n");
}
static void serve_file(Route *mount) {
    extra("X-Content-Type-Options: nosniff\r\n");
    Node *path=node(current->path),*name=node(fresh(STRING));
    I start=node(mount->parts)->len;
    for (I i=start;i<path->len;++i) {
        Node *s=node(path->items[i]);
        if (i!=start) byte(name,'/');
        add(name,s->bytes,s->len);
    }
    Node *files=node(mount->files);
    I index=lookup(files,name);
    if (index<0) { missing(); return; }
    Node *data=node(files->items[index]);
    const char *type=media_type(name);
    Headers *h=&current->headers;
    Interval spans[64];
    int n=h->range && *h->range && !h->if_range && data->len ?
        intervals((char *)h->range,data->len,spans):0;
    if (n<0) {
        extra("Content-Range: bytes */");
        decimal(current->extra,data->len);
        extra("\r\n");
        plain(416,"invalid range: failed to overlap\n");
        return;
    }
    extra("Accept-Ranges: bytes\r\n");
    response(200,type,data->bytes,data->len);
    if (!n) return;
    if (n==1) {
        Interval span=spans[0];
        content_range(current->extra,span,data->len);
        response(206,type,data->bytes+span.lo,span.hi-span.lo+1);
        return;
    }
    Node *boundary=node(name_of("gora-range"));
    for (int i=0;find(data,boundary,0)>=0;++i) {
        if (i==32) return;
        byte(boundary,'a'+i%26);
    }
    Node *mime=node(name_of("multipart/byteranges; boundary="));
    const char *mark=terminated(boundary);
    write_text(mime,mark);
    Node *body=node(fresh(STRING));
    body->bounded=1;
    for (int i=0;i<n;++i) {
        write_text(body,"--"); write_text(body,mark); write_text(body,"\r\n");
        content_range(body,spans[i],data->len);
        write_text(body,"Content-Type: "); write_text(body,type); write_text(body,"\r\n\r\n");
        add(body,data->bytes+spans[i].lo,spans[i].hi-spans[i].lo+1);
        write_text(body,"\r\n");
    }
    write_text(body,"--"); write_text(body,mark); write_text(body,"--\r\n");
    if (!body->overflow) response(206,terminated(mime),body->bytes,body->len);
}
