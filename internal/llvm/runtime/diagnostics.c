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
static void require_kind(V value,const char *kind) {
    if (!matches(value,kind))
        wrong_type(kind,value.tag==RECORD ? node(value)->type : kind_name(value.tag));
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
