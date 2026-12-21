// Body parsing is lazy. Preserve JSON number spelling until field access,
// so echoing an object never rounds a large integer through floating point.
typedef struct { Byte *p,*end; } Decoder;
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
static void json_digits(Decoder *d) {
    Byte *start=d->p;
    while (peek(d)>='0' && peek(d)<='9') ++d->p;
    expect(d->p!=start);
}
static V json_string(Decoder *d) {
    Byte *start=d->p;
    expect(take(d,'"'));
    while (!take(d,'"')) {
        take(d,'\\');
        expect(d->p<d->end);
        ++d->p;
    }
    Node raw={.bytes=start,.len=d->p-start};
    V s=fresh(STRING);
    expect(decode_json(&raw,node(s)));
    return s;
}
static V json_value(Decoder *d,int depth) {
    expect(depth<=128);
    spaces(d);
    if (peek(d)=='"') return json_string(d);
    if (take(d,'{')) {
        V obj=fresh(INPUT);
        spaces(d);
        if (!take(d,'}')) {
            do {
                spaces(d);
                V key=json_string(d);
                spaces(d);
                expect(take(d,':'));
                set_key(node(obj),key,json_value(d,depth+1));
                spaces(d);
            } while (take(d,','));
            expect(take(d,'}'));
        }
        return obj;
    }
    if (take(d,'[')) {
        V a=array(0);
        spaces(d);
        if (!take(d,']')) {
            do {
                insert(node(a),json_value(d,depth+1));
                spaces(d);
            } while (take(d,','));
            expect(take(d,']'));
        }
        return a;
    }
    if (d->end-d->p>=4 && !memcmp(d->p,"null",4)) { d->p+=4; return (V){0}; }
    if (d->end-d->p>=4 && !memcmp(d->p,"true",4)) { d->p+=4; return boolean_value(1); }
    if (d->end-d->p>=5 && !memcmp(d->p,"false",5)) { d->p+=5; return boolean_value(0); }
    Byte *start=d->p;
    take(d,'-');
    if (!take(d,'0')) json_digits(d);
    if (take(d,'.')) json_digits(d);
    if (take(d,'e') || take(d,'E')) {
        if (!take(d,'+')) take(d,'-');
        json_digits(d);
    }
    V value=literal((char *)start,d->p-start);
    value.tag=JSON_NUMBER;
    return value;
}
static V scalar(V v) {
    if (v.tag==STRING || v.tag==BOOL) return retain(v);
    expect(v.tag==JSON_NUMBER);
    Node *s=node(v);
    int negative=s->bytes[0]=='-';
    U max=((U)1<<63)-1+negative,n=0;
    for (I i=negative;i<s->len;++i) {
        unsigned digit=s->bytes[i]-'0';
        expect(digit<=9 && n<=(max-digit)/10);
        n=n*10+digit;
    }
    return integer(negative ? 0-n : n);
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
