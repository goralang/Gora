// OS calls are supplied by the selected LLVM platform module.
extern char *os_arg(int);
extern int os_write(int,const void *,int);
extern int os_kind(char *,U *,int);
extern void *os_open(char *,const char **);
extern int os_read(void *,Byte *,int);
extern void os_close(void *);
extern int os_replace(char *,const Byte *,int);
extern void *os_dir(char *);
extern char *os_next(void *,int *);
extern void os_end(void *);
extern void exit(int) __attribute__((noreturn));
static V error(const char *reason) { return result(name_of(reason),0); }
static V ok(V value) { return result(value,1); }

// ASCII decimal only. Keep the accumulator nonpositive so INT64_MIN
// is representable. A malformed suffix takes precedence over overflow.
API V num_parse_int(V v) {
    Node *s = text(v);
    int negative = s->len && s->bytes[0]=='-';
    I i = negative || (s->len && s->bytes[0]=='+');
    I low = negative ? -9223372036854775807LL-1 : -9223372036854775807LL;
    int invalid = i==s->len, overflow = 0;
    I n = 0;
    for (; i<s->len; ++i) {
        int d = s->bytes[i]-'0';
        if (d<0 || d>9) { invalid=1; break; }
        if (n<(low+d)/10) overflow=1;
        if (!overflow) n=n*10-d;
    }
    drop(v);
    if (invalid) return error("invalid integer");
    if (overflow) return error("integer overflow");
    return ok(integer(negative ? n : -n));
}
API V num_format_int(V v) {
    V out = fresh(STRING);
    display(node(out),integer(number(v)),0,0);
    spend(node(out)->len);
    return out;
}

static int valid(Node *p) {
    for (I i=0;i<p->len;) {
        int c=p->bytes[i];
        if (c<128) { ++i; continue; }
        I end=i+(c<224 ? 2 : c<240 ? 3 : 4);
        if (c<194 || c>244 || end>p->len) return 0;
        int next=p->bytes[i+1];
        if ((c==224 && next<160) || (c==237 && next>=160) ||
            (c==240 && next<144) || (c==244 && next>=144)) return 0;
        while (++i<end) if ((p->bytes[i]&192)!=128) return 0;
    }
    return 1;
}
API V args(void) {
    V out=array(0);
    for (int i=1;;++i) {
        char *s=os_arg(i);
        if (!s) break;
        V v=name_of(s);
        free(s);
        check(valid(node(v)));
        insert(node(out),v);
    }
    return out;
}
// Only the private compiler driver can install this recovery boundary.
// Copy the input into a fresh heap. On an error the entire inner heap
// can be discarded without touching the editor's documents or references.
static _Thread_local void (*escape_analysis)(void);
static _Thread_local Node *capture;
API void driver_escape(void) {
    if (escape_analysis) escape_analysis();
}
API V driver_probe(void *guard,void *invoke,int *depth,V source) {
    check(!shared && !escape_analysis);
    Node *s=text(source);
    V diagnostics=fresh(STRING);
    capture=node(diagnostics);
    capture->bounded=1;
    Heap outer=local_heap;
    int saved=*depth;
    local_heap=(Heap){0};
    *depth=0;
    V input=part(s,0,s->len);
    void (*run)(void (*)(void *),void *,void (**)(void))=guard;
    run(invoke,&input,&escape_analysis);
    cleanup();
    *depth=saved;
    local_heap=outer;
    capture=0;
    drop(source);
    return diagnostics;
}
static int stream(int fd,const Byte *p,int n) {
    if (capture && fd==2) { add(capture,p,n); return 1; }
    while (n>0) {
        int sent=os_write(fd,p,n);
        if (sent<=0) return 0;
        p+=sent; n-=sent;
    }
    return 1;
}
static void output(int fd,const void *p,int n) {
    if (!stream(fd,p,n)) { cleanup(); exit(1); }
}
static V send_text(int fd,V v) {
    V out=v.tag!=STRING ? error("expected UTF-8 text") :
        stream(fd,node(v)->bytes,node(v)->len) ? ok((V){0}) : error("cannot write output");
    drop(v);
    return out;
}
API V io_write_stdout(V v) { return send_text(1,v); }
API V io_write_stderr(V v) { return send_text(2,v); }

// Paths are converted to terminated byte sequences only at the OS boundary.
static char *path_name(Node *s) {
    for (I i=0;i<s->len;++i) if (!s->bytes[i]) return 0;
    char *name=resize(0,s->len+1);
    if (s->len) memcpy(name,s->bytes,s->len);
    name[s->len]=0;
    return name;
}
typedef const char *(*HostCall)(const char *,char **,I);
static int editor_ready(HostCall,I);
// Only the CLI driver imports this ABI. Application modules have no
// reference to the host object. Strings are borrowed for one synchronous call.
API V driver_call(void *callback,V op,V arguments) {
    Node *a=get(arguments,ARRAY);
    HostCall call=callback;
    char *method=path_name(text(op));
    check(method!=0);
    if (same(method,"editor-ready") && a->len==1) {
        int ready=editor_ready(call,number(a->items[0]));
        free(method); drop(op); drop(arguments);
        return name_of(ready<0 ? "error" : ready ? "yes" : "");
    }
    char **argv=resize(0,(a->len+1)*sizeof(char *));
    for (I i=0;i<a->len;++i) {
        argv[i]=path_name(text(a->items[i]));
        check(argv[i]!=0);
    }
    argv[a->len]=0;
    V reply;
    if (same(method,"editor-kind") && a->len==1) {
        int k=os_kind(argv[0],0,0);
        reply=name_of(k==2 ? "directory" : k==1 ? "file" : "");
    } else reply=name_of(call(method,argv,a->len));
    for (I i=0;i<a->len;++i) free(argv[i]);
    free(method); free(argv);
    drop(op); drop(arguments);
    return reply;
}
static const char *read_bounded(char *name,Node *data,I limit,int detailed) {
    const char *err=0;
    void *f=os_open(name,&err);
    if (!f) return detailed ? err : "cannot open file";
    Byte buf[16384];
    const char *reason=0;
    for (;;) {
        I left=limit-data->len;
        int n=os_read(f,buf,left<16384 ? (int)left+1 : 16384);
        if (!n) break;
        if (n<0) { reason="cannot read file"; break; }
        if (n>limit-data->len) { reason="file too large"; break; }
        add(data,buf,n);
    }
    os_close(f);
    return reason;
}
static const char *read_bytes(char *name,Node *data,I limit) {
    return read_bounded(name,data,limit,0);
}
static V read_path(char *name,I tag) {
    if (!name || os_kind(name,0,1)!=1) return error("expected a regular file");
    V data=fresh(tag);
    const char *reason=read_bytes(name,node(data),LIMIT);
    if (!reason && tag==STRING && !valid(node(data))) reason="invalid UTF-8";
    if (!reason) return ok(data);
    drop(data);
    return error(reason);
}
static V read_as(V path,I tag) {
    char *name=path.tag==STRING ? path_name(node(path)) : 0;
    V r=path.tag==STRING ? read_path(name,tag) : error("expected a file path");
    free(name); drop(path);
    return r;
}
API V read_file(V path) { return read_as(path,STRING); }
API V fs_read_bytes(V path) { return read_as(path,BYTES); }
API V fs_read_lines(V path) {
    V r=read_file(path);
    if (!success(r)) return r;
    V data=payload(r), lines=array(0);
    Node *s=node(data);
    for (I i=0;i<s->len;) {
        if (node(lines)->len==65536) {
            drop(data); drop(lines);
            return error("too many lines");
        }
        I end=i;
        while (end<s->len && s->bytes[end]!=10) ++end;
        int cr=end<s->len && end>i && s->bytes[end-1]==13;
        insert(node(lines),part(s,i,end-cr));
        i=end+1;
    }
    drop(data);
    return ok(lines);
}
static V write_as(V path,V data,I tag) {
    V out;
    if (path.tag!=STRING || data.tag!=tag)
        out=error(tag==BYTES ? "expected a file path and bytes" : "expected a file path and text");
    else {
        char *name=path_name(node(path));
        Node *s=node(data);
        int rc=name ? os_replace(name,s->bytes,s->len) : 3;
        free(name);
        out=rc==0 ? ok((V){0}) : error(rc==1 ? "expected a regular file" :
                                       rc==2 ? "cannot create file" : "cannot write file");
    }
    drop(path); drop(data);
    return out;
}
API V write_file(V path,V data) { return write_as(path,data,STRING); }
API V fs_write_bytes(V path,V data) { return write_as(path,data,BYTES); }
API V fs_write_lines(V path,V lines) {
    V data=fresh(STRING);
    const char *why="expected an array of strings";
    if (lines.tag==ARRAY) {
        Node *a=node(lines);
        why=0;
        for (I i=0;i<a->len;++i) {
            V s=a->items[i];
            if (s.tag!=STRING) { why="expected an array of strings"; break; }
            if (node(s)->len>=LIMIT-node(data)->len) { why="file too large"; break; }
            add(node(data),node(s)->bytes,node(s)->len);
            byte(node(data),10);
        }
    }
    drop(lines);
    if (!why) return write_file(path,data);
    drop(path); drop(data);
    return error(why);
}

static int segment(Node *s) {
    if (!s->len || s->bytes[s->len-1]=='.' || s->bytes[s->len-1]==' ') return 0;
    for (I i=0;i<s->len;) {
        int c=rune(s,&i);
        if (c<32 || (127<=c && c<=159) || c==':' || c=='\\') return 0;
    }
    return 1;
}
static int exact(char *parent,Node *part) {
    void *dir=os_dir(parent);
    if (!dir) return 0;
    int found=0,bad=0;
    while (!found) {
        char *name=os_next(dir,&bad);
        if (!name) break;
        found=length(name)==part->len && !memcmp(name,part->bytes,part->len);
        free(name);
    }
    os_end(dir);
    return found;
}
static char *child(char *parent,Node *name) {
    I n=length(parent);
    char *s=resize(0,n+name->len+2);
    memcpy(s,parent,n);
    if (n && parent[n-1]!='/') s[n++]='/';
    memcpy(s+n,name->bytes,name->len);
    s[n+name->len]=0;
    return s;
}
// The caller trusts the root. Match each subsequent component exactly,
// rejecting symlinks/reparse points before descending to the next one.
static char *local(V base,V rel,U *id,int kind) {
    if (base.tag!=STRING || rel.tag!=STRING) return 0;
    char *p=path_name(node(base));
    Node *s=node(rel);
    for (I i=0;p;) {
        I end=i;
        while (end<s->len && s->bytes[end]!='/') ++end;
        V v=part(s,i,end);
        char *next=segment(node(v)) && exact(p,node(v)) ? child(p,node(v)) : 0;
        drop(v); free(p); p=next;
        if (!p) break;
        int k=os_kind(p,id,0);
        if (k!=(end==s->len ? kind : 2)) { free(p); return 0; }
        if (end==s->len) return p;
        i=end+1;
    }
    return 0;
}
API V fs_read_local(V base,V rel) {
    char *p=local(base,rel,0,1);
    V r=base.tag!=STRING || rel.tag!=STRING ? error("invalid path") : read_path(p,STRING);
    free(p); drop(base); drop(rel);
    return r;
}
static V base64(Node *s) {
    static const char digits[]="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    V v=fresh(STRING);
    Node *p=node(v);
    p->capacity=p->len=4*((s->len+2)/3);
    if (p->len) p->bytes=resize(0,p->len);
    for (I i=0,j=0;i<s->len;i+=3) {
        int x=s->bytes[i]<<16;
        if (i+1<s->len) x|=s->bytes[i+1]<<8;
        if (i+2<s->len) x|=s->bytes[i+2];
        p->bytes[j++]=digits[x>>18];
        p->bytes[j++]=digits[(x>>12)&63];
        p->bytes[j++]=i+1<s->len ? digits[(x>>6)&63] : '=';
        p->bytes[j++]=i+2<s->len ? digits[x&63] : '=';
    }
    return v;
}
static int descending(const void *x,const void *y) {
    return ascending(y,x);
}
static int enqueue(char *path,Node *todo,Node *key) {
    void *dir=os_dir(path);
    if (!dir) return 0;
    I start=todo->len;
    int bad=0;
    while (!bad) {
        char *s=os_next(dir,&bad);
        if (!s) break;
        if (*s!='.') {
            V next=part(key,0,key->len);
            if (key->len) byte(node(next),'/');
            for (I i=0;s[i];++i) if (s[i]=='\\') bad=1;
            write_text(node(next),s);
            if (!valid(node(next))) bad=1;
            insert(todo,next);
        }
        free(s);
    }
    os_end(dir);
    if (todo->len>start) qsort(todo->items+start,todo->len-start,sizeof(V),descending);
    return !bad;
}
static V tree_files(char *root,Node *excluded,U *ids) {
    V tasks=array(0), rows=array(0);
    Node *todo=node(tasks);
    insert(todo,name_of(""));
    I left=LIMIT;
    V reason=name_of("invalid file");
    int bad=0;
    while (!bad && todo->len) {
        V key=todo->items[--todo->len];
        char *path=node(key)->len ? child(root,node(key)) : root;
        U id[2];
        int kind=os_kind(path,id,0);
        if (kind==2) bad=!enqueue(path,todo,node(key));
        else if (kind==1) {
            for (I i=0;i<excluded->len;++i) {
                if (ids[2*i]==id[0] && ids[2*i+1]==id[1]) {
                    drop(reason);
                    reason=concat(name_of("excluded: "),retain(excluded->items[i]));
                    bad=1;
                    break;
                }
            }
            if (!bad) {
                V data=fresh(STRING);
                const char *err=node(rows)->len>=4096 ? "file too large" : read_bytes(path,node(data),left);
                if (err) {
                    if (same(err,"file too large")) { drop(reason); reason=name_of("too large"); }
                    bad=1;
                } else {
                    left-=node(data)->len;
                    V row=array(3);
                    insert(node(row),retain(key));
                    insert(node(row),base64(node(data)));
                    insert(node(row),integer(node(data)->len));
                    insert(node(rows),row);
                }
                drop(data);
            }
        } else bad=1;
        if (path!=root) free(path);
        drop(key);
    }
    drop(tasks);
    drop(bad ? rows : reason);
    return result(bad ? reason : rows,!bad);
}
API V fs_read_tree(V base,V rel,V excluded) {
    V out;
    if (base.tag!=STRING || rel.tag!=STRING || excluded.tag!=ARRAY) out=error("invalid input");
    else {
        char *root=local(base,rel,0,2);
        I n=node(excluded)->len,i=0;
        U *ids=resize(0,(n+1)*2*sizeof(U));
        if (!root) out=error("expected a directory");
        else {
            for (;i<n;++i) {
                char *name=local(base,node(excluded)->items[i],ids+2*i,1);
                if (!name) break;
                free(name);
            }
            out=i==n ? tree_files(root,node(excluded),ids) : error("invalid exclusion");
        }
        free(root); free(ids);
    }
    drop(base); drop(rel); drop(excluded);
    return out;
}

static int hex_digit(int c) {
    if ('0'<=c && c<='9') return c-'0';
    if ('a'<=c && c<='f') return c-'a'+10;
    if ('A'<=c && c<='F') return c-'A'+10;
    return -1;
}
static int hex4(Node *s,I i) {
    if (i+4>s->len) return -1;
    int n=0;
    for (int j=0;j<4;j++) {
        int d=hex_digit(s->bytes[i+j]);
        if (d<0) return -1;
        n=16*n+d;
    }
    return n;
}
static int decode_json(Node *s,Node *out,int strict) {
    if (!s->len || s->bytes[0]!='"') return 0;
    for (I i=1;i<s->len;) {
        int c=s->bytes[i++];
        if (c<32) return 0;
        if (c=='"') {
            while (i<s->len) {
                c=s->bytes[i++];
                if (c!=' ' && c!=9 && c!=10 && c!=13) return 0;
            }
            return 1;
        }
        if (c!='\\') { byte(out,c); continue; }
        if (i==s->len) return 0;
        c=s->bytes[i++];
        switch (c) {
        case '"': case '\\': case '/': byte(out,c); break;
        case 'b': byte(out,8); break;
        case 'f': byte(out,12); break;
        case 'n': byte(out,10); break;
        case 'r': byte(out,13); break;
        case 't': byte(out,9); break;
        case 'u':
            c=hex4(s,i);
            if (c<0) return 0;
            i+=4;
            if (c>=0xd800 && c<=0xdbff && i+6<=s->len && s->bytes[i]=='\\' && s->bytes[i+1]=='u') {
                int low=hex4(s,i+2);
                if (low>=0xdc00 && low<=0xdfff) {
                    c=0x10000+(c-0xd800)*1024+low-0xdc00;
                    i+=6;
                }
            }
            if (strict && c>=0xd800 && c<=0xdfff) return 0;
            encode(out,c>=0xd800 && c<=0xdfff ? 0xfffd : c);
            break;
        default: return 0;
        }
    }
    return 0;
}
API V data_decode_string(V v) {
    V s=fresh(STRING);
    int yes=v.tag==STRING && decode_json(node(v),node(s),0);
    drop(v);
    if (yes) return ok(s);
    drop(s);
    return error("invalid JSON string");
}
API V data_encode(V v) {
    if (v.tag==RESULT || v.tag==BYTES) { drop(v); return error("expected JSON data"); }
    if (v.tag!=OBJECT && remaining(v,0,LIMIT,0)<0) { drop(v); return error("data too large"); }
    V s=fresh(STRING);
    node(s)->bounded=1;
    display(node(s),v,1,0);
    drop(v);
    if (!node(s)->overflow) return ok(s);
    drop(s);
    return error("data too large");
}

// Immutable snapshots. Only the local value tag changes, even if the node
// still has aliases. Raw bytes never enter a string operation unchecked.
API V bytes_from_text(V v) {
    require_tag(v,STRING);
    v.tag=BYTES;
    return v;
}
API V bytes_to_text(V v) {
    if (v.tag!=BYTES) { drop(v); return error("expected bytes"); }
    if (!valid(node(v))) { drop(v); return error("invalid UTF-8"); }
    v.tag=STRING;
    return ok(v);
}
API V bytes_from_array(V v) {
    if (v.tag!=ARRAY) { drop(v); return error("expected an array"); }
    Node *a=node(v);
    V out=fresh(BYTES);
    for (I i=0;i<a->len;++i) {
        V x=a->items[i];
        if (x.tag!=INT || x.bits<0 || x.bits>255) {
            drop(v);
            drop(out);
            return error("expected byte in 0..255");
        }
        byte(node(out),(Byte)x.bits);
    }
    drop(v);
    return ok(out);
}
API V bytes_concat(V a,V b) {
    const char *reason=0;
    if (a.tag!=BYTES || b.tag!=BYTES) reason="expected bytes";
    else if (node(a)->len>LIMIT-node(b)->len) reason="data too large";
    if (reason) {
        drop(a);
        drop(b);
        return error(reason);
    }
    V out=fresh(BYTES);
    add(node(out),node(a)->bytes,node(a)->len);
    add(node(out),node(b)->bytes,node(b)->len);
    drop(a);
    drop(b);
    return ok(out);
}
