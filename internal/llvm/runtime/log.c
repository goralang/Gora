// Only a validated, literal event identifier and fixed metadata cross
// this boundary. The caller's context never enters a formatter or queue.
enum { LOG_CAP=128, LOG_REQUEST_LIMIT=16 };
typedef struct { Byte bytes[256]; int n; } LogLine;
static LogLine log_queue[LOG_CAP];
static int log_head,log_count,log_stopping,log_done,log_failed;
static void *log_gate;

static void log_writer(void *unused) {
    (void)unused;
    os_lock(log_gate);
    for (;;) {
        while (!log_count && !log_stopping) os_wait_slot(log_gate,1000);
        if (!log_count) break;
        LogLine item=log_queue[log_head];
        log_head=(log_head+1)%LOG_CAP;
        --log_count;
        os_unlock(log_gate,0);
        int written=stream(2,item.bytes,item.n);
        os_lock(log_gate);
        if (!written) { log_failed=1; break; }
    }
    log_done=1;
    os_unlock(log_gate,0);
}
static const char *send_log(Diagnostic *line) {
    line->bytes[line->n++]='\n';
    if (!current) return stream(2,line->bytes,line->n) ? 0 : "cannot write log";
    if (current->logs>=LOG_REQUEST_LIMIT) return "log budget exceeded";
    ++current->logs;
    // Start on first use, never wait for I/O while holding either gate.
    os_lock(slots);
    if (!log_gate) {
        log_gate=os_gate();
        if (log_gate && !os_thread(log_writer,0)) {
            os_lock(log_gate);
            os_unlock(log_gate,1);
            log_gate=0;
        }
    }
    void *gate=log_gate;
    os_unlock(slots,0);
    if (!gate) return "log worker unavailable";
    os_lock(gate);
    const char *why=0;
    if (log_failed) why="cannot write log";
    else if (log_count>=LOG_CAP) why="log queue full";
    else {
        LogLine *item=&log_queue[(log_head+log_count)%LOG_CAP];
        check(line->n<=(int)sizeof(item->bytes));
        memcpy(item->bytes,line->bytes,line->n);
        item->n=line->n;
        ++log_count;
    }
    os_unlock(gate,0);
    return why;
}
// Called only once all requests have released their slots. As with HTTP
// stats, a stuck stderr cannot prevent shutdown indefinitely.
static int finish_logs(void) {
    if (!log_gate) return 1;
    os_lock(log_gate);
    log_stopping=1;
    os_unlock(log_gate,0);
    I end=os_time()+100;
    os_lock(log_gate);
    while (!log_done) {
        I left=end-os_time();
        if (left<=0) { os_unlock(log_gate,0); return 0; }
        os_wait_slot(log_gate,(int)left);
    }
    os_unlock(log_gate,1);
    return 1;
}
static int event_name(Node *s) {
    if (s->len<1 || s->len>64) return 0;
    for (I i=0;i<s->len;++i) {
        int c=s->bytes[i];
        if ((c>='a' && c<='z') || (c>='A' && c<='Z') || decimal_digit(c)
            || c=='_' || c=='.' || c=='-') continue;
        return 0;
    }
    return 1;
}
static V event_log(V event,V detail,const char *level,int access) {
    Node *name=text(event);
    const char *why=0;
    if (!event_name(name)) why="invalid log event";
    else if (access && !current) why="expected HTTP request";
    else if (access && (detail.tag!=INT || detail.bits<100 || detail.bits>599))
        why="invalid log status";
    I now=os_unix_ms();
    if (!why && now==-1) why="clock unavailable";
    if (!why) {
        Diagnostic d;
        d.n=0;
        note(&d,"{\"event\":\"");
        for (int i=0;i<name->len;++i) d.bytes[d.n++]=name->bytes[i];
        note(&d,"\",\"level\":\"");
        note(&d,level);
        note(&d,"\",\"unix_ms\":");
        note_number(&d,now);
        if (access) {
            note(&d,",\"status\":");
            note_number(&d,detail.bits);
            note(&d,",\"elapsed_ms\":");
            note_number(&d,os_time()-current->start);
        } else if (detail.tag!=NONE) note(&d,",\"detail\":\"[redacted]\"");
        note(&d,"}");
        why=send_log(&d);
    }
    drop(event); drop(detail);
    return why ? error(why) : ok((V){0});
}
API V log_info(V event,V detail) { return event_log(event,detail,"info",0); }
API V log_warn(V event,V detail) { return event_log(event,detail,"warn",0); }
API V log_error(V event,V detail) { return event_log(event,detail,"error",0); }
API V log_access(V event,V status) { return event_log(event,status,"access",1); }
