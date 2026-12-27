// Legacy HTTP objects preserve numeric spelling until field access.
// Document decoding (including strict requests) converts exact int64 tokens.
typedef struct { Byte *p,*end; int cli,bad; I left; int strict; const char *why; } Decoder;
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
    if (!decode_json(&raw,node(s),d->strict) || (d->cli && (d->left-=node(s)->len)<0)) {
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
        if (d->cli && depth>=MAX_DEPTH) {
            if (d->strict) d->why="JSON too deep";
            return malformed(d);
        }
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
                if (d->strict && lookup(node(v),node(key))>=0) {
                    d->why="duplicate JSON key";
                    drop(key);
                    break;
                }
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
static V decode_document(V raw,int strict) {
    if (strict && raw.tag!=STRING) { drop(raw); return error("expected JSON text"); }
    Node *s=text(raw);
    if (!s->len) { drop(raw); return error("invalid JSON"); }
    Decoder d={s->bytes,s->bytes+s->len,1,0,LIMIT,strict,0};
    V value=json_value(&d,0);
    spaces(&d);
    int complete=!d.bad && d.p==d.end;
    drop(raw);
    if (complete) {
        // Charge a decoded request once, using the decoder's exact budget.
        // A CLI has no shared request heap.
        spend(LIMIT-d.left);
        return ok(value);
    }
    drop(value);
    return error(d.why ? d.why : d.left<0 ? "data too large" : "invalid JSON");
}
API V data_decode(V raw) { return decode_document(raw,0); }
API V json_decode(V raw) { return decode_document(raw,1); }
API V json_encode(V value) { return data_encode(value); }
API V json_kind(V value) { return data_kind(value); }

// A missing field or element is an error. A present JSON null is ok(none).
static V json_read(V value,I tag);
// Both arguments and the optional fallback are owned. A stored null is a
// value and goes through the scalar reader, just like an explicit fallback.
static V json_field(V obj,V key,I tag,V *fallback) {
    const char *why=0;
    V out={0};
    if (obj.tag!=DICT) why="expected JSON object";
    else if (key.tag!=STRING) why="expected JSON key";
    else {
        I i=lookup(node(obj),node(key));
        if (i>=0) out=retain(node(obj)->items[i]);
        else if (fallback) {
            out=*fallback;
            *fallback=(V){0};
        } else why="missing JSON field";
    }
    drop(obj); drop(key);
    if (fallback) drop(*fallback);
    return why ? error(why) : tag==NONE ? ok(out) : json_read(out,tag);
}
API V json_get(V obj,V key) { return json_field(obj,key,NONE,0); }
API V json_get_int(V obj,V key) { return json_field(obj,key,INT,0); }
API V json_get_float(V obj,V key) { return json_field(obj,key,FLOAT,0); }
API V json_get_string(V obj,V key) { return json_field(obj,key,STRING,0); }
API V json_get_bool(V obj,V key) { return json_field(obj,key,BOOL,0); }
API V json_get_int_or(V obj,V key,V fallback) { return json_field(obj,key,INT,&fallback); }
API V json_get_float_or(V obj,V key,V fallback) { return json_field(obj,key,FLOAT,&fallback); }
API V json_get_string_or(V obj,V key,V fallback) { return json_field(obj,key,STRING,&fallback); }
API V json_get_bool_or(V obj,V key,V fallback) { return json_field(obj,key,BOOL,&fallback); }
API V json_at(V array,V index) {
    const char *why=0;
    V out={0};
    if (array.tag!=ARRAY) why="expected JSON array";
    else if (index.tag!=INT || index.bits<0 || index.bits>=node(array)->len)
        why="invalid JSON index";
    else out=retain(node(array)->items[index.bits]);
    drop(array); drop(index);
    return why ? error(why) : ok(out);
}
static V json_as(V value,I tag,const char *why) {
    if (value.tag==tag) return ok(value);
    drop(value);
    return error(why);
}
API V json_as_string(V v) { return json_as(v,STRING,"expected JSON string"); }
API V json_as_bool(V v) { return json_as(v,BOOL,"expected JSON boolean"); }
// Plain integer tokens reach JSON_NUMBER only outside int64. Do not
// silently switch to decimal rounding when an integer exceeds that range.
static int large_integer(V v) {
    if (v.tag!=JSON_NUMBER) return 0;
    Node *s=node(v);
    for (I i=0;i<s->len;++i)
        if (s->bytes[i]=='.' || s->bytes[i]=='e' || s->bytes[i]=='E') return 0;
    return 1;
}
API V json_as_int(V v) {
    if (large_integer(v)) { drop(v); return error("integer overflow"); }
    return json_as(v,INT,"expected JSON integer");
}
API V json_as_float(V v) {
    if (v.tag==INT) return num_to_float(v);
    if (large_integer(v)) { drop(v); return error("integer overflow"); }
    if (v.tag==JSON_NUMBER) {
        v.tag=STRING;
        return num_parse_float(v);
    }
    return json_as(v,FLOAT,"expected JSON number");
}
static V json_read(V value,I tag) {
    return tag==INT ? json_as_int(value) : tag==FLOAT ? json_as_float(value)
         : tag==STRING ? json_as_string(value) : json_as_bool(value);
}
// A proven homogeneous snapshot needs neither a copy nor a scan. Otherwise
// use the scalar readers in order. Conversion must never rewrite an alias
// of the decoded document, even when a later element fails.
static V json_many(V v,I tag) {
    if (v.tag!=ARRAY) { drop(v); return error("expected JSON array"); }
    Node *a=node(v);
    if (!a->len || a->element_tag==tag) return ok(v);
    V out=array(0);
    for (I i=0;i<a->len;++i) {
        spend(16);
        V item=retain(a->items[i]);
        if (item.tag!=tag) {
            V read=json_read(item,tag);
            int valid=success(read);
            item=payload(read);
            if (!valid) {
                V msg=name_of("at index ");
                display(node(msg),integer(i),0,0);
                write_text(node(msg),": ");
                add(node(msg),text(item)->bytes,text(item)->len);
                drop(item); drop(out); drop(v);
                return error_text(msg);
            }
        }
        insert(node(out),item);
    }
    drop(v);
    return ok(out);
}
API V json_as_ints(V v) { return json_many(v,INT); }
API V json_as_floats(V v) { return json_many(v,FLOAT); }
API V json_as_bools(V v) { return json_many(v,BOOL); }
API V json_as_strings(V v) { return json_many(v,STRING); }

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
