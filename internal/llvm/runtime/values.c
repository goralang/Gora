// Freestanding source for values.ll. Only the maintainer regenerates this
// module. The generated code uses no C headers, platform structs or C++ ABI.
// API functions consume V arguments unless explicitly marked borrowed.
#define API static
typedef long long I;
typedef unsigned long long U;
typedef unsigned char Byte;
typedef struct { I tag, bits; } V;
enum { NONE, INT, BOOL, STRING, ARRAY, DICT, RECORD, OBJECT, RESULT, REQUEST, INPUT, JSON_NUMBER, CHANNEL, EVENTS, BYTES, FLOAT };
enum { LIMIT = 16 << 20, MAX_DEPTH = 64 };
extern void *malloc(U);
extern void *realloc(void *, U);
extern void free(void *);
extern int memcmp(const void *, const void *, U);
extern void *memcpy(void *, const void *, U);
static void fault(const char *,const char *) __attribute__((noreturn));
static void require_tag(V,I);
static void require_kind(V,const char *);
static void require_index(I,I);
static void output(int, const void *, int);

static void check(int ok) { if (!ok) fault("[R005] ","invalid runtime state"); }
static void type_check(int ok) { if (!ok) fault("[R001] ","type error: incompatible value"); }
static void check_bounds(int ok) { if (!ok) fault("[R002] ","index out of bounds: invalid slice"); }
static void limit(int ok) { if (!ok) fault("[R004] ","resource limit exceeded: value size"); }
static V integer(I n) { return (V){INT, n}; }
static V boolean_value(int b) { return (V){BOOL, !!b}; }
static I number(V v) { require_tag(v,INT); return v.bits; }
static I length(const char *s) { I n = 0; while (s[n]) ++n; return n; }
static int same(const char *a, const char *b) {
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}

// Nodes are managed by reference count. The intrusive list also owns a
// cleanup path for exit/error during argument evaluation, before slot stores.
typedef struct Node Node;
struct Node {
    Node *next, *prev;
    I refs, len, capacity;
    Byte *bytes;
    V *items, *keys;
    int *index;
    const char *type;
    int success, bounded, overflow, element_tag;
};
// The CLI uses a private heap. A handler and its tasks borrow the same
// request heap while holding its gate. Published startup nodes are immutable.
typedef struct { Node *head; I steps, chars, used, calls, iterations, input_size; } Heap;
static _Thread_local Heap local_heap;
static _Thread_local Heap *shared;
static Heap *heap(void) { return shared ? shared : &local_heap; }
#define live (heap()->head)
static _Thread_local Node *line;
static _Thread_local I budget;
static void spend(I n) {
    if (shared) {
        if (n<0 || n>LIMIT-shared->used) fault("[R004] ","resource limit exceeded: request budget");
        shared->used+=n;
    }
}
static V input_field(V,V,int);
static V read_body(void);
static I channel_next(V);
static V channel_item(void);
static void tick(void);
static Node *node(V v) { return (Node *)v.bits; }
static Node *get(V v, I tag) { require_tag(v,tag); return node(v); }
static Node *text(V v) { return get(v, STRING); }
static V fresh(I tag) {
    Node *p = malloc(sizeof(Node));
    if (!p) fault("[R004] ","resource limit exceeded: allocation failed");
    *p = (Node){.refs=1, .next=live};
    if (live) live->prev = p;
    live = p;
    return (V){tag, (I)p};
}
static int immediate(V v) { return v.tag<STRING || v.tag==FLOAT; }
static int scalar_field(V v) { return immediate(v) || v.tag==STRING; }
static double real(V);
static void render_real(Node *,V);
static void destroy(Node *p) {
    if (p->next) p->next->prev = p->prev;
    if (p->prev) p->prev->next = p->next;
    else live = p->next;
    free(p->items);
    free(p->keys);
    free(p->index);
    free(p->bytes);
    free(p);
}
API void verify_clean(void) { check(live == 0); }
API void cleanup(void) {
    while (live) destroy(live);
}
static V retain(V v) {
    if (!immediate(v) && node(v)->refs >= 0) node(v)->refs++;
    return v;
}
API V read_slot(V *slot) { return retain(*slot); }
API void drop(V v) {
    // A dynamically typed function may build a long chain of result values.
    // Release that chain iteratively rather than consuming the machine stack.
    while (v.tag == RESULT) {
        Node *wrapper = node(v);
        if (wrapper->refs<0 || --wrapper->refs) return;
        v = wrapper->items[0];
        destroy(wrapper);
    }
    if (immediate(v)) return;
    Node *p = node(v);
    if (p->refs<0 || --p->refs) return;
    if (p->items) {
        for (I i = 0; i < p->len; ++i) {
            drop(p->items[i]);
            if (p->keys) drop(p->keys[i]);
        }
    }
    destroy(p);
}
API void put(V *slot, V value, I assign) {
    if (assign) {
        require_tag(value,slot->tag);
        if (value.tag == RECORD) require_kind(value,node(*slot)->type);
    }
    drop(*slot);
    *slot = value;
}

static void *resize(void *buf, I n) {
    void *p = realloc(buf, n);
    if (!p) fault("[R004] ","resource limit exceeded: allocation failed");
    return p;
}
static void add(Node *out, const void *s, I n) {
    if (out->bounded && (out->overflow || n > LIMIT - out->len)) { out->overflow=1; return; }
    limit(n >= 0 && n <= LIMIT - out->len);
    if (n == 0) return;
    if (out->capacity < out->len + n) {
        I cap = out->capacity * 2;
        if (cap < out->len + n) cap = out->len + n;
        out->capacity = cap > LIMIT ? LIMIT : cap;
        out->bytes = resize(out->bytes, out->capacity);
    }
    memcpy(out->bytes + out->len, s, n);
    out->len += n;
}
static void byte(Node *out, Byte c) { add(out, &c, 1); }
static void write_text(Node *out, const char *s) { add(out, s, length(s)); }
API V literal(const char *s, I n) {
    V v = fresh(STRING);
    add(node(v), s, n);
    return v;
}
static V name_of(const char *s) { return literal(s, length(s)); }
static V part(Node *s, I lo, I hi) {
    check_bounds(lo >= 0 && lo <= hi && hi <= s->len);
    return literal(lo == hi ? "" : (const char *)s->bytes + lo, hi-lo);
}
static int compare(Node *a, Node *b) {
    I n = a->len < b->len ? a->len : b->len;
    int d = n ? memcmp(a->bytes, b->bytes, n) : 0;
    return d ? d : (int)(a->len - b->len);
}
API V equal(V x, V y, I invert) {
    int eq = x.tag == y.tag;
    if (x.tag != NONE && y.tag != NONE) {
        require_tag(y,x.tag);
        type_check(scalar_field(x) || x.tag == BYTES);
        eq = x.tag==FLOAT ? real(x)==real(y) : x.tag == STRING || x.tag == BYTES ? !compare(node(x), node(y)) : x.bits == y.bits;
    }
    drop(x); drop(y);
    return boolean_value(eq != invert);
}
API V concat(V x, V y) {
    Node *a = text(x), *b = text(y);
    spend(a->len+b->len);
    if (a->refs != 1) {
        V copy = part(a, 0, a->len);
        drop(x);
        x = copy;
    }
    add(node(x), b->bytes, b->len);
    drop(y);
    return x;
}

// Count every occurrence of a shared child. The work of walking an
// expanded graph is bounded by its remaining byte and nesting budgets.
static I charge(I left, I n) { limit(n <= left); return left - n; }
static I remaining(V v, I depth, I left, int strict) {
    if (left < 0 || immediate(v)) return left;
    Node *p = node(v);
    if (v.tag == STRING || v.tag == JSON_NUMBER) return left - p->len;
    if (v.tag > RECORD) {
        type_check(!strict);
        return -1;
    }
    if (depth >= MAX_DEPTH) {
        if (strict) fault("[R004] ","resource limit exceeded: container depth");
        return -1;
    }
    left -= p->len * (v.tag == DICT ? 48 : 16);
    for (I i=0; left>=0 && i<p->len; ++i) {
        if (p->keys) left -= text(p->keys[i])->len;
        left = remaining(p->items[i], depth+1, left, strict);
    }
    return left;
}
static I measure(V v, I depth, I left) {
    left = remaining(v, depth, left, 1);
    limit(left >= 0);
    return left;
}
static void reserve(Node *p, I n) {
    if (n <= p->capacity) return;
    limit(n <= LIMIT/16);
    I cap = p->capacity * 2;
    p->capacity = cap < n ? n : cap;
    p->items = resize(p->items, p->capacity * sizeof(V));
}
// RECORD alone is not a proof of homogeneity. The first item witnesses
// the declaration identity as long as the cached tag remains positive.
static int same_element_type(V a, V b) {
    return a.tag == b.tag && (a.tag != RECORD || same(node(a)->type, node(b)->type));
}
static void insert(Node *p, V item) {
    reserve(p, p->len + 1);
    // A positive tag certifies every element of this snapshot. Construction,
    // slicing and copy-on-write all pass through this append path.
    if (!p->len) p->element_tag = item.tag;
    else if (p->element_tag > 0 && !same_element_type(p->items[0], item)) p->element_tag = 0;
    p->items[p->len++] = item;
}
API V array(I n) {
    V a = fresh(ARRAY);
    reserve(node(a), n);
    return a;
}
// Array construction borrows the new container and moves each element.
API void fill(V a, I i, V item) {
    Node *p = get(a, ARRAY);
    check(i == p->len && i < p->capacity);
    insert(p, item);
    if (p->len == p->capacity) spend(LIMIT-measure(a, 0, LIMIT));
}

// Open addressing maps UTF-8 keys to their first insertion position.
static I bucket(Node *p, Node *key) {
    U h = 2166136261;
    for (I i=0; i<key->len; ++i) h = (h ^ key->bytes[i]) * 16777619;
    U mask = 2*p->capacity - 1;
    U pos = h & mask;
    while (p->index[pos] && compare(text(p->keys[p->index[pos]-1]), key))
        pos = (pos + 1) & mask;
    return pos;
}
static void grow_map(Node *p) {
    if (p->capacity > p->len) return;
    reserve(p, p->len + 1);
    p->keys = resize(p->keys, p->capacity * sizeof(V));
    p->index = resize(p->index, 2*p->capacity * sizeof(int));
    for (I i=0; i<2*p->capacity; ++i) p->index[i] = 0;
    for (I i=0; i<p->len; ++i) p->index[bucket(p, text(p->keys[i]))] = i+1;
}
static I lookup(Node *p, Node *key) {
    return p->len ? p->index[bucket(p, key)] - 1 : -1;
}
static void set_key(Node *p, V key, V value) {
    grow_map(p);
    I b = bucket(p, text(key)), i = p->index[b]-1;
    if (i < 0) {
        i = p->len++;
        p->keys[i] = key;
        p->index[b] = i+1;
    } else {
        drop(key);
        drop(p->items[i]);
    }
    p->items[i] = value;
}
// RHS evaluations already retained aliases, including self-appends.
static Node *detach(V *slot) {
    Node *old = node(*slot);
    if (old->refs == 1) return old;
    V copy = fresh(slot->tag);
    Node *p = node(copy);
    for (I i=0; i<old->len; ++i) {
        V child = retain(old->items[i]);
        if (old->keys) set_key(p, retain(old->keys[i]), child);
        else insert(p, child);
    }
    put(slot, copy, 0);
    return p;
}
API void append(V *slot, V next) {
    Node *p = get(*slot, ARRAY);
    I left = measure(next, 1, LIMIT-16);
    if (p->len == p->capacity || p->refs != 1) left=charge(left, p->len * 16);
    spend(LIMIT-left);
    insert(detach(slot), next);
}
API void store_item(V *slot, V key, V next) {
    I left = measure(next, 1, LIMIT);
    Node *p = node(*slot);
    if (slot->tag == ARRAY) {
        I i = number(key);
        require_index(i,p->len);
        spend(LIMIT-charge(left, (p->len+1)*16));
        p = detach(slot);
        // A changed element can either break or restore homogeneity.
        if (!same_element_type(p->items[i], next)) p->element_tag = -1;
        drop(p->items[i]);
        p->items[i] = next;
    } else {
        require_tag(*slot,DICT);
        left = charge(left, 48 + text(key)->len);
        if (p->refs != 1) left=charge(left, p->len*48);
        spend(LIMIT-left);
        set_key(detach(slot), key, next);
    }
}
API V push(V a, V item) {
    append(&a, item);
    measure(a, 0, LIMIT);
    return a;
}
API V dict_new(void) { return fresh(DICT); }
API V dict_has(V d, V key) {
    I i = lookup(get(d, DICT), text(key));
    drop(d); drop(key);
    return boolean_value(i >= 0);
}
API V dict_get_or(V d, V key, V fallback) {
    Node *p = get(d, DICT);
    I i = lookup(p, text(key));
    // The value tag cannot distinguish a missing key from a stored none.
    // Retain before dropping the inputs, which may alias one another.
    if (i >= 0) {
        V found = retain(p->items[i]);
        drop(fallback);
        fallback = found;
    }
    drop(d); drop(key);
    return fallback;
}
API V dict_keys(V d) {
    Node *p = get(d, DICT);
    V a = array(p->len);
    for (I i=0; i<p->len; ++i) fill(a, i, retain(p->keys[i]));
    drop(d);
    return a;
}

static int matches(V v, const char *kind) {
    if (same(kind, "$float")) return v.tag == FLOAT;
    if (same(kind, "int")) return v.tag == INT;
    if (same(kind, "string")) return v.tag == STRING;
    if (same(kind, "bool")) return v.tag == BOOL;
    return v.tag == RECORD && same(node(v)->type, kind);
}
static void check_field(V v, int record) {
    if (scalar_field(v) || v.tag == INPUT) return;
    Node *a = get(v, ARRAY);
    measure(v, 0, LIMIT);
    for (I i=0; i<a->len; ++i) {
        V x = a->items[i];
        if (record) type_check(scalar_field(x));
        else if (x.tag != RECORD) check_field(x, 0);
    }
}
API V object(const char *type) {
    V v = fresh(*type ? RECORD : OBJECT);
    node(v)->type = type;
    return v;
}
// Initialization borrows the object and transfers ownership of the field.
API void init_field(V obj, const char *name, const char *kind, V value) {
    if (*kind) require_kind(value,kind);
    else check_field(value, obj.tag == RECORD);
    if (shared && value.tag!=RECORD)
        spend(value.tag==INPUT ? shared->input_size : LIMIT-measure(value,0,LIMIT));
    set_key(node(obj), name_of(name), value);
}
static V fetch(V v, V key, int strict) {
    Node *p = node(v);
    I i = lookup(p, text(key));
    type_check(i >= 0 || !strict);
    V out = i < 0 ? (V){0} : retain(p->items[i]);
    drop(v); drop(key);
    return out;
}
API V field(V v, const char *name) {
    if (v.tag==INPUT) return input_field(v,name_of(name),1);
    if (v.tag==REQUEST) {
        if (!same(name,"json")) return fetch(v,name_of(name),1);
        drop(v);
        return read_body();
    }
    type_check(v.tag == OBJECT || v.tag == RECORD);
    return fetch(v, name_of(name), 1);
}
API V result(V value, I success) {
    V v = fresh(RESULT);
    node(v)->success = success;
    insert(node(v), value);
    return v;
}
API V error_text(V value) {
    require_tag(value,STRING);
    return result(value, 0);
}
// Contract guards borrow their argument, just like require_kind.
API void check_kind(V value, const char *kind) { require_kind(value, kind); }
API V checked_result(V v, const char *ok, const char *err) {
    Node *p = get(v, RESULT);
    require_kind(p->items[0],p->success ? ok : err);
    return v;
}
// Test borrows the result. Exactly one match arm then consumes it.
API I success(V v) { return get(v, RESULT)->success; }
API V payload(V v) {
    V out = retain(get(v, RESULT)->items[0]);
    drop(v);
    return out;
}
static const char *kind_name(I tag) {
    static const char *names[] = {"none","int","bool","string","array","dict","record","object","result","request","object","number","channel","events","bytes","float"};
    return names[tag];
}
API V data_kind(V v) {
    V out = name_of(kind_name(v.tag));
    drop(v);
    return out;
}

// All inputs originate from decoded source literals or validated slices.
// Indices in the iterator are byte offsets, so scanning text stays linear.
static I advance(Node *s, I pos) {
    check_bounds(pos >= 0 && pos < s->len);
    do { ++pos; } while (pos < s->len && (s->bytes[pos] & 192) == 128);
    return pos;
}
static int rune(Node *s, I *pos) {
    I i = *pos;
    I end = *pos = advance(s, i);
    int c = s->bytes[i++];
    if (c >= 128) c &= 63 >> (end-i);
    while (i < end) c = c*64 + (s->bytes[i++] & 63);
    return c;
}
static void encode(Node *o, int c) {
    if (c < 128) { byte(o,c); return; }
    int n = c < 2048 ? 1 : c < 65536 ? 2 : 3;
    byte(o, (n == 1 ? 192 : n == 2 ? 224 : 240) | (c >> (6*n)));
    while (n) { --n; byte(o, 128 | ((c >> (6*n)) & 63)); }
}
static I offset(Node *s, I i, I count) {
    check_bounds(count >= 0);
    while (count--) i = advance(s, i);
    return i;
}
API V byte_len(V v) {
    I n = text(v)->len;
    drop(v);
    return integer(n);
}
API V rune_count(V v) {
    Node *s = text(v);
    I n = 0;
    for (I i=0; i<s->len; i=advance(s,i)) ++n;
    drop(v);
    return integer(n);
}
API V len(V v) {
    if (v.tag != ARRAY && v.tag != BYTES && v.tag != DICT) return rune_count(v);
    I n = node(v)->len;
    drop(v);
    return integer(n);
}
API V byte_slice(V v, V start, V end) {
    Node *s = text(v);
    I lo = number(start), hi = number(end);
    check_bounds(lo >= 0 && hi >= lo && hi <= s->len);
    if ((lo<s->len && (s->bytes[lo]&192)==128) || (hi<s->len && (s->bytes[hi]&192)==128))
        fault("[R002] ","index out of bounds: invalid UTF-8 boundary");
    V out = part(s, lo, hi);
    drop(v);
    return out;
}
API V slice(V v, V start, V end, I bounds) {
    I lo = bounds & 1 ? number(start) : 0;
    I hi = bounds & 2 ? number(end) : 0;
    check_bounds(lo >= 0 && (!(bounds & 2) || hi >= lo));
    V out;
    if (v.tag == BYTES) {
        Node *s = node(v);
        out = part(s,lo,bounds & 2 ? hi : s->len);
        out.tag = BYTES;
    } else if (v.tag == ARRAY) {
        Node *p = node(v);
        if (!(bounds & 2)) hi = p->len;
        check_bounds(lo >= 0 && lo <= hi && hi <= p->len);
        out = array(hi-lo);
        for (I i=lo; i<hi; ++i) insert(node(out),retain(p->items[i]));
        if (shared) spend(LIMIT-measure(out,0,LIMIT));
    } else {
        Node *s = text(v);
        I a = offset(s, 0, lo);
        I b = bounds & 2 ? offset(s, a, hi-lo) : s->len;
        out = part(s, a, b);
    }
    drop(v);
    return out;
}
API V index_value(V v, V key) {
    if (v.tag==INPUT) return input_field(v,key,0);
    if (v.tag == DICT || v.tag == RECORD || v.tag == OBJECT) return fetch(v, key, 0);
    I i = number(key);
    V out;
    if (v.tag == BYTES) {
        Node *s = node(v);
        require_index(i,s->len);
        out = integer(s->bytes[i]);
    } else if (v.tag == STRING) {
        Node *s = text(v);
        I lo = 0, count = 0;
        while (lo<s->len && (i<0 || count<i)) {
            lo = advance(s,lo);
            ++count;
        }
        if (lo==s->len) require_index(i,count);
        out = part(s, lo, advance(s,lo));
    } else {
        Node *a = get(v, ARRAY);
        require_index(i,a->len);
        out = retain(a->items[i]);
    }
    drop(v);
    return out;
}
// The loop holds its own snapshot. Borrow it until the loop exits.
// The driver owns one long-lived event loop. It yields at the host wait
// call, independent of the finite iteration budget of each compilation.
API V driver_events(void) { return fresh(EVENTS); }
API I more(V v,I pos,I end) {
    if (v.tag==EVENTS) {
        // A request gets a fresh CLI iteration budget without resetting the
        // enclosing event loop or disturbing other heaps.
        local_heap.steps=local_heap.chars=0;
        return 1;
    }
    if (shared) {
        if (++shared->iterations>1000000) fault("[R004] ","resource limit exceeded: iterations");
        tick();
    }
    return v.tag==CHANNEL ? channel_next(v) : pos<end;
}
API I size(V v) {
    if (v.tag==CHANNEL || v.tag==EVENTS) return 0;
    type_check(v.tag == ARRAY || v.tag == STRING || v.tag == BYTES);
    return node(v)->len;
}
// A two-variable loop borrows the source for both reads. No key array or
// second hash lookup is needed, even for a dictionary with overwritten keys.
API I pair_size(V v) { return v.tag == DICT ? node(v)->len : size(v); }
API V pair_key(V v, I ordinal) {
    if (v.tag == DICT) return retain(node(v)->keys[ordinal]);
    return integer(ordinal);
}
API I next_pos(V v, I i) { return v.tag == STRING ? advance(node(v),i) : i+1; }
API V item(V v, I i) {
    if (v.tag==EVENTS) return integer(i);
    if (v.tag == STRING || v.tag == BYTES) {
        if (++heap()->chars > LIMIT) fault("[R004] ","resource limit exceeded: iterations");
        if (v.tag==BYTES) return integer(node(v)->bytes[i]);
        return part(node(v), i, advance(node(v),i));
    }
    if (++heap()->steps > 1000000) fault("[R004] ","resource limit exceeded: iterations");
    if (v.tag==CHANNEL) return channel_item();
    if (v.tag==DICT) return retain(node(v)->items[i]);
    return retain(get(v, ARRAY)->items[i]);
}

static int at(Node *s, Node *pat, I pos) {
    return pos >= 0 && pat->len <= s->len-pos &&
        (!pat->len || !memcmp(s->bytes+pos, pat->bytes, pat->len));
}
static I find(Node *s, Node *pat, I pos) {
    for (I i=pos; i<=s->len-pat->len; ++i)
        if (at(s,pat,i)) return i;
    return -1;
}
API V contains(V v, V pattern) {
    int yes = find(text(v),text(pattern),0) >= 0;
    drop(v); drop(pattern);
    return boolean_value(yes);
}
API V starts_with(V v, V pattern) {
    int yes = at(text(v),text(pattern),0);
    drop(v); drop(pattern);
    return boolean_value(yes);
}
API V ends_with(V v, V pattern) {
    Node *s = text(v), *pat = text(pattern);
    int yes = at(s,pat,s->len-pat->len);
    drop(v); drop(pattern);
    return boolean_value(yes);
}
API V split(V v, V pattern) {
    Node *s = text(v), *pat = text(pattern);
    V out = array(0);
    I pos = 0;
    if (!pat->len) {
        while (pos < s->len) {
            I end = advance(s,pos);
            limit(node(out)->len + 3 <= LIMIT/16);
            insert(node(out), part(s,pos,end));
            pos = end;
        }
    } else {
        for (;;) {
            I i = find(s,pat,pos);
            insert(node(out), part(s,pos,i < 0 ? s->len : i));
            if (i < 0) break;
            pos = i + pat->len;
        }
    }
    spend(LIMIT-measure(out, 0, LIMIT));
    drop(v); drop(pattern);
    return out;
}
API V join(V v, V sep) {
    Node *p = get(v, ARRAY), *s = text(sep);
    V out = fresh(STRING);
    for (I i=0; i<p->len; ++i) {
        Node *x = text(p->items[i]);
        if (i) add(node(out), s->bytes, s->len);
        add(node(out), x->bytes, x->len);
    }
    drop(v); drop(sep);
    spend(node(out)->len);
    return out;
}
API V replace(V v, V from, V to) {
    Node *s = text(v), *a = text(from), *b = text(to);
    V out = fresh(STRING);
    I pos = 0;
    if (!a->len) add(node(out), b->bytes, b->len);
    while (pos < s->len) {
        I i = a->len ? find(s,a,pos) : advance(s,pos);
        add(node(out), s->bytes+pos, (i < 0 ? s->len : i)-pos);
        if (i < 0) break;
        add(node(out), b->bytes, b->len);
        pos = i+a->len;
    }
    drop(v); drop(from); drop(to);
    spend(node(out)->len);
    return out;
}
API V trim(V v) {
    Node *s = text(v);
    I lo=s->len, hi=0;
    for (I pos=0; pos<s->len;) {
        I start=pos;
        int c=rune(s,&pos);
        if ((c>=9 && c<=13) || c==32 || c==0x85 || c==0xa0 || c==0x1680 ||
            (c>=0x2000 && c<=0x200a) || c==0x2028 || c==0x2029 ||
            c==0x202f || c==0x205f || c==0x3000) continue;
        if (lo > start) lo=start;
        hi=pos;
    }
    V out = part(s, hi ? lo : 0, hi);
    drop(v);
    spend(node(out)->len);
    return out;
}

typedef struct { int first, last, lower, upper, alpha, digit; } Range;
static const Range ranges[] = {
#include "ranges.inc"
};
static Range properties(int c) {
    I lo=0, hi=sizeof(ranges)/sizeof(*ranges);
    while (lo < hi) {
        I mid = (lo+hi)/2;
        if (ranges[mid].last < c) lo=mid+1;
        else hi=mid;
    }
    return ranges[lo].first <= c ? ranges[lo] : (Range){0};
}
static V classify(V v, int digit) {
    Node *s=text(v);
    I pos=0;
    int yes=0;
    if (s->len) {
        Range r=properties(rune(s,&pos));
        yes = pos==s->len && (digit ? r.digit : r.alpha);
    }
    drop(v);
    return boolean_value(yes);
}
API V is_alpha(V v) { return classify(v,0); }
API V is_digit(V v) { return classify(v,1); }
static V convert(V v, int upper_case) {
    Node *s=text(v);
    V out=fresh(STRING);
    for (I pos=0; pos<s->len;) {
        int c=rune(s,&pos);
        Range r=properties(c);
        encode(node(out), c+(upper_case ? r.upper : r.lower));
    }
    drop(v);
    spend(node(out)->len);
    return out;
}
API V upper(V v) { return convert(v,1); }
API V lower(V v) { return convert(v,0); }


// Buffer the entire print statement. A failed argument or an oversized
// expansion must not leave a partial line on stdout.
static void quoted(Node *out, Node *s) {
    static const char hex[] = "0123456789abcdef";
    byte(out,'"');
    for (I i=0; i<s->len;) {
        I start=i;
        int c=rune(s,&i);
        switch (c) {
        case '"': write_text(out,"\\\""); break;
        case '\\': write_text(out,"\\\\"); break;
        case '\n': write_text(out,"\\n"); break;
        case '\r': write_text(out,"\\r"); break;
        case '\t': write_text(out,"\\t"); break;
        case '\b': write_text(out,"\\b"); break;
        case '\f': write_text(out,"\\f"); break;
        default:
            if (c < 32 || c == '<' || c == '>' || c == '&' || c == 0x2028 || c == 0x2029) {
                write_text(out,"\\u");
                for (int shift=12; shift>=0; shift-=4) byte(out, hex[(c>>shift)&15]);
            } else add(out,s->bytes+start,i-start);
        }
    }
    byte(out,'"');
}
extern void qsort(void *, U, U, int (*)(const void *, const void *));
static int ascending(const void *x, const void *y) {
    return compare(node(*(const V *)x),node(*(const V *)y));
}
static void display(Node *o, V v, int json, I depth) {
    if (o->overflow) return;
    if (depth>128) fault("[R004] ","resource limit exceeded: display depth");
    if (v.tag == NONE) { write_text(o,json ? "null" : "none"); return; }
    if (v.tag == BOOL) { write_text(o,v.bits ? "true" : "false"); return; }
    if (v.tag == FLOAT) { render_real(o,v); return; }
    if (v.tag == INT) {
        U n = v.bits < 0 ? 0-(U)v.bits : (U)v.bits;
        if (v.bits < 0) byte(o,'-');
        Byte buf[20];
        I i=20;
        do { buf[--i]='0'+n%10; n/=10; } while (n);
        add(o,buf+i,20-i);
        return;
    }
    Node *p=node(v);
    if (v.tag==BYTES) {
        write_text(o,"<bytes ");
        display(o,integer(p->len),0,depth+1);
        byte(o,'>');
        return;
    }
    if (v.tag==JSON_NUMBER) { add(o,p->bytes,p->len); return; }
    if (v.tag == STRING) {
        if (json) quoted(o,p);
        else add(o,p->bytes,p->len);
    } else if (v.tag == RESULT) {
        write_text(o,p->success ? "{true " : "{false ");
        display(o,p->items[0],0,depth+1);
        byte(o,'}');
    } else if (v.tag == ARRAY) {
        byte(o,'[');
        for (I i=0; i<p->len; ++i) {
            if (i) byte(o,json ? ',' : ' ');
            display(o,p->items[i],json,depth+1);
        }
        byte(o,']');
    } else {
        int dict=v.tag==DICT && !json;
        int record=v.tag==RECORD && !json;
        if (record) { byte(o,'{'); write_text(o,p->type); byte(o,' '); }
        write_text(o,dict || json ? "{" : "map[");
        // Record and anonymous field names are identifiers, sorted by name.
        // Dictionary iteration follows insertion order, including overwrites.
        V *keys=p->keys;
        Node *scratch=0;
        if (!dict && p->len>1) {
            scratch=node(fresh(STRING));
            scratch->bytes=resize(0,p->len*sizeof(V));
            keys=(V *)scratch->bytes;
            memcpy(keys,p->keys,p->len*sizeof(V));
            qsort(keys,p->len,sizeof(V),ascending);
        }
        for (I i=0; i<p->len && !o->overflow; ++i) {
            I pos=keys==p->keys ? i : lookup(p,node(keys[i]));
            if (i) write_text(o,json ? "," : dict ? ", " : " ");
            display(o,keys[i],dict || json,depth+1);
            write_text(o,dict && !json ? ": " : ":");
            display(o,p->items[pos],dict || json,depth+1);
        }
        if (scratch) destroy(scratch);
        byte(o,dict || json ? '}' : ']');
        if (record) byte(o,'}');
    }
}
API void print(V v) {
    if (!line) {
        line=node(fresh(STRING));
        budget=LIMIT;
    } else byte(line,' ');
    V inner=v;
    while (inner.tag==RESULT) inner=node(inner)->items[0];
    if (inner.tag==DICT || inner.tag==ARRAY || inner.tag==RECORD)
        budget=measure(inner,0,budget);
    display(line,v,0,0);
    drop(v);
}
API void newline(void) {
    if (line) {
        if (line->len) output(1,line->bytes,line->len);
        destroy(line);
        line=0;
    }
    output(1,"\n",1);
}
