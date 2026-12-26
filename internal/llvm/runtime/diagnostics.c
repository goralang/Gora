// No allocation or user data on the failure path. Each thread (including a
// request task) points at a compiler-owned module name and its current token.
static _Thread_local const char *source_file;
static _Thread_local I source_line,source_column;
API void locate(const char *file,I row,I column) {
    source_file=file;
    source_line=row;
    source_column=column;
}

typedef struct { Byte bytes[4096]; int n; } Diagnostic;
static void note(Diagnostic *d,const char *s) {
    while (*s && d->n<4095) {
        Byte c=*s++;
        d->bytes[d->n++]=c<32 || c==127 ? '?' : c;
    }
}
static void note_number(Diagnostic *d,I n) {
    U magnitude=(U)n;
    if (n<0) { note(d,"-"); magnitude=0-magnitude; }
    char buf[21];
    int i=20;
    buf[i]=0;
    do { buf[--i]='0'+magnitude%10; magnitude/=10; } while (magnitude);
    note(d,buf+i);
}
static void start_diagnostic(Diagnostic *d,const char *code) {
    d->n=0;
    note(d,code);
    if (source_file) {
        const char *file=source_file;
        I n=length(file);
        if (n>3584) {
            note(d,"...");
            file+=n-3584;
            while (((Byte)*file&192)==128) ++file;
        }
        note(d,file);
        note(d,":"); note_number(d,source_line);
        note(d,":"); note_number(d,source_column);
        note(d," ");
    }
}
static void write_diagnostic(Diagnostic *d) {
    d->bytes[d->n++]='\n';
    // A failed log write must not exit the whole process in an HTTP worker.
    stream(2,d->bytes,d->n);
}
static void timeout_error(void) {
    Diagnostic d;
    start_diagnostic(&d,"[R004] ");
    note(&d,"resource limit exceeded: request deadline");
    write_diagnostic(&d);
    reject(504);
}
static void report_failure(Diagnostic *d) __attribute__((noreturn));
static void report_failure(Diagnostic *d) {
    write_diagnostic(d);
    driver_escape();
    request_abort();
    cleanup();
    exit(1);
}
static void fault(const char *code,const char *detail) {
    Diagnostic d;
    start_diagnostic(&d,code);
    note(&d,detail);
    report_failure(&d);
}
static void wrong_type(const char *expected,const char *actual) {
    Diagnostic d;
    start_diagnostic(&d,"[R001] ");
    note(&d,"type error: expected "); note(&d,expected);
    note(&d,", got "); note(&d,actual);
    report_failure(&d);
}
static void require_tag(V value,I tag) {
    if (value.tag!=tag) wrong_type(kind_name(tag),kind_name(value.tag));
}
// Compare the entire name. A module path may itself contain a bracket.
static int array_member(V value,const char *kind,I tag) {
    if (value.tag!=tag) return 0;
    if (tag!=RECORD) return 1;
    const char *type=node(value)->type;
    ++kind;
    while (*type && *type==*kind) { ++type; ++kind; }
    return !*type && *kind==']' && !kind[1];
}
static void require_array(Node *p,const char *kind,I tag) {
    if (!p->len || (p->element_tag==tag && array_member(p->items[0],kind,tag))) return;
    for (I i=0;i<p->len;++i) {
        V item=p->items[i];
        if (!array_member(item,kind,tag)) {
            Diagnostic d;
            start_diagnostic(&d,"[R001] ");
            note(&d,"type error: expected "); note(&d,kind);
            note(&d,", got "); note(&d,tag==RECORD && item.tag==RECORD ? node(item)->type : kind_name(item.tag));
            note(&d," at index "); note_number(&d,i);
            report_failure(&d);
        }
    }
    // An indexed write can restore homogeneity. Published startup values
    // are immutable and may be read simultaneously by different handlers.
    if (p->refs>=0) p->element_tag=tag;
}
static void require_kind(V value,const char *kind) {
    if (value.tag==ARRAY && *kind=='[') {
        if (same(kind,"[int]")) return require_array(node(value),kind,INT);
        if (same(kind,"[string]")) return require_array(node(value),kind,STRING);
        if (same(kind,"[float]")) return require_array(node(value),kind,FLOAT);
        if (same(kind,"[bool]")) return require_array(node(value),kind,BOOL);
        if (kind[length(kind)-1]==']') return require_array(node(value),kind,RECORD);
    }
    if (!matches(value,kind)) {
        const char *actual=value.tag==RECORD ? node(value)->type : kind_name(value.tag);
        if (value.tag==RECORD && same(actual,"float")) actual="record float";
        if (same(kind,"float")) kind="record float";
        wrong_type(same(kind,"$float") ? "float" : kind,actual);
    }
}
static void require_index(I i,I count) {
    if (i>=0 && i<count) return;
    Diagnostic d;
    start_diagnostic(&d,"[R002] ");
    note(&d,"index out of bounds: index "); note_number(&d,i);
    note(&d,", length "); note_number(&d,count);
    report_failure(&d);
}

// runtime.ll uses these entry points for checked scalar operations.
API I as(V v,I tag) { require_tag(v,tag); return v.bits; }
API void overflow_error(void) { fault("[R003] ","arithmetic error: integer overflow"); }
API void zero_error(void) { fault("[R003] ","arithmetic error: division by zero"); }
API void depth_error(void) { fault("[R004] ","resource limit exceeded: call depth"); }
API void memory_error(void) { fault("[R004] ","resource limit exceeded: allocation failed"); }
API void exit_error(void) { fault("[R005] ","invalid exit code"); }

// Failures are local to the current test process. Reuse normal source sites.
API V test_assert(V condition,V message) {
    require_tag(condition,BOOL);
    Node *s=text(message);
    if (!condition.bits) {
        Diagnostic d;
        start_diagnostic(&d,"[T001] ");
        note(&d,"assertion failed: ");
        for (I i=0;i<s->len && d.n<4092;++i) {
            Byte c=s->bytes[i];
            d.bytes[d.n++]=c<32 || c==127 ? '?' : c;
        }
        report_failure(&d);
    }
    drop(message);
    return condition;
}
API V test_equal(V actual,V expected) {
    V match=equal(retain(actual),retain(expected),0);
    if (!match.bits) {
        V detail=name_of("expected ");
        Node *out=node(detail);
        out->bounded=1;
        display(out,expected,1,0);
        write_text(out,", got ");
        display(out,actual,1,0);
        return test_assert(match,detail);
    }
    drop(actual);
    drop(expected);
    return match;
}
