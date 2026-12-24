// CLI input is buffered across calls. Both operations consume exactly their
// own bytes, including when a pipe write contains several complete frames.
extern int os_stdin(Byte *,int);
static Byte input_buffer[8192];
static int input_pos,input_end;
static int refill_input(void) {
    if (input_pos < input_end) return 1;
    input_pos=0;
    input_end=os_stdin(input_buffer,sizeof(input_buffer));
    return input_end;
}
// A search can yield between a header and its body, or in the middle of
// a UTF-8 sequence. Keep partial bytes private until a complete read.
// Only the editor driver polls, on the outer CLI heap.
static V pending_input;
static int fill_input(Node *p,I count,int line_mode,HostCall poll,const char **bad) {
    while (line_mode || p->len<count) {
        if (poll && input_pos>=input_end && !*poll("stdin-ready",0,0)) return 0;
        int n=refill_input();
        if (n<=0) {
            if (n<0) *bad="cannot read input";
            else if (!line_mode || !p->len) *bad="end of input";
            break;
        }
        int start=input_pos;
        if (line_mode) {
            while (input_pos<input_end && input_buffer[input_pos]!='\n') ++input_pos;
        } else {
            int available=input_end-input_pos;
            int chunk=count-p->len<available ? (int)(count-p->len) : available;
            input_pos+=chunk;
        }
        if (input_pos-start>LIMIT-p->len) *bad="input too large";
        if (!*bad) add(p,input_buffer+start,input_pos-start);
        // Leave the delimiter for the normal read, even on a successful poll.
        if (line_mode && input_pos<input_end) {
            if (!poll) {
                ++input_pos;
                if (p->len && p->bytes[p->len-1]=='\r') --p->len;
            }
            break;
        }
        if (poll && (*bad || (line_mode && p->len>8193))) return -1;
    }
    return 1;
}
static int editor_ready(HostCall poll,I count) {
    check(!capture && !shared && count>=-1 && count<=LIMIT);
    if (!pending_input.tag) pending_input=fresh(STRING);
    const char *bad=0;
    int ready=fill_input(node(pending_input),count,count<0,poll,&bad);
    return bad ? -1 : ready;
}
static V read_input(I count,int line_mode) {
    V v=pending_input.tag ? pending_input : fresh(STRING);
    pending_input=(V){0};
    Node *p=node(v);
    const char *bad=0;
    fill_input(p,count,line_mode,0,&bad);
    if (!bad && !valid(p)) bad="invalid UTF-8";
    if (!bad) return ok(v);
    drop(v);
    return error(bad);
}
API V io_read_line(void) { return read_input(0,1); }
API V io_read_exact(V count) {
    if (count.tag==INT && count.bits>=0 && count.bits<=LIMIT)
        return read_input(count.bits,0);
    drop(count);
    return error("invalid byte count");
}

// Use forward slashes in editor paths on every platform. Keep drive letters
// case-insensitive, without silently accepting UNC or device paths.
static int drive(Node *p) {
    if (p->len<3 || p->bytes[1]!=':' || p->bytes[2]!='/') return 0;
    int c=p->bytes[0]|32;
    return c>='a' && c<='z';
}
static int safe_local(Node *p) {
    int base=drive(p) ? 3 : 1;
    if (!p->len || (base==1 && p->bytes[0]!='/')) return 0;
    if (base==3 && p->bytes[0]>='a') p->bytes[0]-=32;
    for (I i=base;i<p->len;) {
        I j=i;
        while (j<p->len && p->bytes[j]!='/') ++j;
        Node seg={.bytes=p->bytes+i,.len=j-i};
        if (!segment(&seg)) return 0;
        i=j+1;
    }
    return valid(p);
}
API V fs_from_uri(V uri) {
    Node *s=text(uri);
    I i=0;
    if (s->len>=8 && !memcmp(s->bytes,"file:///",8)) i=7;
    else if (s->len>=17 && !memcmp(s->bytes,"file://localhost/",17)) i=16;
    if (!i) { drop(uri); return error("expected local file URI"); }
    V path=fresh(STRING);
    Node *p=node(path);
    int bad=0;
    while (i<s->len) {
        int c=s->bytes[i++];
        if (c=='?' || c=='#') { bad=1; break; }
        if (c=='%') {
            if (i+2>s->len) { bad=1; break; }
            int a=hex_digit(s->bytes[i++]),b=hex_digit(s->bytes[i++]);
            if (a<0 || b<0 || (a*16+b)=='/') { bad=1; break; }
            c=a*16+b;
        }
        byte(p,c);
    }
    drop(uri);
    if (p->len>=4 && p->bytes[2]==':') {
        V stripped=part(p,1,p->len);
        drop(path); path=stripped; p=node(path);
        if (!drive(p)) bad=1;
    }
    if (!bad && valid(p) && safe_local(p)) return ok(path);
    drop(path);
    return error("invalid local file URI");
}
API V fs_to_uri(V path) {
    Node *s=text(path);
    V copy=part(s,0,s->len);
    drop(path);
    Node *p=node(copy);
    if (p->len>=2 && p->bytes[1]==':')
        for (I i=0;i<p->len;i++) if (p->bytes[i]=='\\') p->bytes[i]='/';
    if (!safe_local(p)) { drop(copy); return error("invalid absolute path"); }
    V out=name_of(drive(p) ? "file:///" : "file://");
    node(out)->bounded=1;
    const char *hex="0123456789ABCDEF";
    for (I i=0;i<p->len;++i) {
        int c=p->bytes[i];
        if ((c>='a' && c<='z') || (c>='A' && c<='Z') || (c>='0' && c<='9') ||
            c=='/' || c==':' || c=='-' || c=='_' || c=='.' || c=='~') byte(node(out),c);
        else { byte(node(out),'%'); byte(node(out),hex[c>>4]); byte(node(out),hex[c&15]); }
    }
    drop(copy);
    if (!node(out)->overflow) return ok(out);
    drop(out);
    return error("URI too large");
}
API V fs_read_dir(V path) {
    char *dir=path_name(text(path));
    drop(path);
    void *h=dir ? os_dir(dir) : 0;
    free(dir);
    if (!h) return error("cannot open directory");
    V out=array(0);
    Node *p=node(out);
    I left=LIMIT;
    int bad=0;
    while (!bad) {
        char *s=os_next(h,&bad);
        if (!s) break;
        if (!same(s,".") && !same(s,"..")) {
            V name=name_of(s);
            left-=16+node(name)->len;
            if (!valid(node(name)) || left<0 || p->len>=65536) { bad=1; drop(name); }
            else insert(p,name);
        }
        free(s);
    }
    os_end(h);
    if (bad) { drop(out); return error("cannot list directory"); }
    if (p->len) qsort(p->items,p->len,sizeof(V),ascending);
    return ok(out);
}
