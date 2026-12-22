// The same grammar serves HTTP bodies and CLI data.decode. HTTP preserves
// all numeric spelling until field access. CLI converts exact int64 tokens.
typedef struct { Byte *p,*end; int cli,bad; I left; } Decoder;
static int peek(Decoder *d) { return d->p<d->end ? *d->p : -1; }
static int take(Decoder *d,int c) {
    if (peek(d)!=c) return 0;
    ++d->p;
    return 1;
}
static void spaces(Decoder *d) {
    while (take(d,' ') || take(d,'\t') || take(d,'\r') || take(d,'\n')) {}
}
static void expect(int ok) { if (!ok) reject(400); }
static V malformed(Decoder *d) {
    d->bad=1;
    return (V){0};
}
static int json_digits(Decoder *d) {
    Byte *start=d->p;
    while (peek(d)>='0' && peek(d)<='9') ++d->p;
    return d->p!=start;
}
static V json_string(Decoder *d) {
    Byte *start=d->p;
    if (!take(d,'"')) return malformed(d);
    while (!take(d,'"')) {
        take(d,'\\');
        if (d->p==d->end) return malformed(d);
        ++d->p;
    }
    Node raw={.bytes=start,.len=d->p-start};
    V s=fresh(STRING);
    if (!decode_json(&raw,node(s)) || (d->cli && (d->left-=node(s)->len)<0)) {
        drop(s);
        return malformed(d);
    }
    return s;
}
static int as_integer(Byte *s,I len,I *result) {
    int negative=s[0]=='-';
    U max=((U)1<<63)-1+negative,n=0;
    for (I i=negative;i<len;++i) {
        unsigned digit=s[i]-'0';
        if (digit>9 || n>(max-digit)/10) return 0;
        n=n*10+digit;
    }
    *result=negative ? 0-n : n;
    return 1;
}
static V json_value(Decoder *d,int depth) {
    if (depth>128) return malformed(d);
    spaces(d);
    if (peek(d)=='"') return json_string(d);
    if (peek(d)=='{' || peek(d)=='[') {
        if (d->cli && depth>=MAX_DEPTH) return malformed(d);
        int map=*d->p++=='{';
        int close=map ? '}' : ']';
        V v=map ? fresh(d->cli ? DICT : INPUT) : array(0);
        spaces(d);
        if (take(d,close)) return v;
        do {
            if (d->cli && (d->left-=map ? 48 : 16)<0) break;
            V key={0};
            if (map) {
                spaces(d);
                key=json_string(d);
                spaces(d);
                if (d->bad || !take(d,':')) { drop(key); break; }
            }
            V item=json_value(d,depth+1);
            if (d->bad) { drop(key); break; }
            if (map) set_key(node(v),key,item);
            else insert(node(v),item);
            spaces(d);
            if (take(d,close)) return v;
        } while (take(d,','));
        drop(v);
        return malformed(d);
    }
    if (d->end-d->p>=4 && !memcmp(d->p,"null",4)) { d->p+=4; return (V){0}; }
    if (d->end-d->p>=4 && !memcmp(d->p,"true",4)) { d->p+=4; return boolean_value(1); }
    if (d->end-d->p>=5 && !memcmp(d->p,"false",5)) { d->p+=5; return boolean_value(0); }
    Byte *start=d->p;
    take(d,'-');
    if (!take(d,'0') && !json_digits(d)) return malformed(d);
    if (take(d,'.') && !json_digits(d)) return malformed(d);
    if (take(d,'e') || take(d,'E')) {
        if (!take(d,'+')) take(d,'-');
        if (!json_digits(d)) return malformed(d);
    }
    if (d->cli) {
        I n;
        if (as_integer(start,d->p-start,&n)) return integer(n);
        if ((d->left-=d->p-start)<0) return malformed(d);
    }
    V value=literal((char *)start,d->p-start);
    value.tag=JSON_NUMBER;
    return value;
}
API V data_decode(V raw) {
    Node *s=text(raw);
    if (!s->len) { drop(raw); return error("invalid JSON"); }
    Decoder d={s->bytes,s->bytes+s->len,1,0,LIMIT};
    V value=json_value(&d,0);
    spaces(&d);
    int complete=!d.bad && d.p==d.end;
    drop(raw);
    if (complete) return ok(value);
    drop(value);
    return error(d.left<0 ? "data too large" : "invalid JSON");
}
static V scalar(V v) {
    if (v.tag==STRING || v.tag==BOOL) return retain(v);
    I n=0;
    expect(v.tag==JSON_NUMBER && as_integer(node(v)->bytes,node(v)->len,&n));
    return integer(n);
}
static V input_field(V v,V key,int strict) {
    V x=fetch(v,key,0);
    if (x.tag==INPUT || (!strict && x.tag==NONE)) return x;
    V out;
    if (x.tag==ARRAY) {
        Node *a=node(x);
        out=array(a->len);
        for (I i=0;i<a->len;++i) fill(out,i,scalar(a->items[i]));
    } else out=scalar(x);
    drop(x);
    return out;
}
