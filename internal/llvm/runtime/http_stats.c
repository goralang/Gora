// The slot gate protects both the admission decision and its counters. Only
// a fixed numeric snapshot crosses the boundary to the diagnostic writer.
extern char *getenv(const char *);
extern I os_pid(void);
static void *slots;
static int connections;
enum { RUNNING, DRAINING, GRACEFUL, TIMED_OUT };
typedef struct {
    I admitted,completed,peak,overload_rejected,start_failures,shutdown_rejected;
    I read_timeouts,write_timeouts,request_timeouts;
    I limit,active,drain_active,uptime_ms,drain_ms;
    int state;
} HttpStats;
static HttpStats stats,terminal;
static I started_at,draining_at;
static void *report_gate;
static int report_now,reported;

static int stats_enabled(void) {
    const char *s=getenv("GORA_HTTP_STATS");
    if (!s || same(s,"0")) return 0;
    if (same(s,"1")) return 1;
    fault("[R005] ","GORA_HTTP_STATS must be 0 or 1");
}
static void count_timeout(I *counter) {
    if (!report_gate) return;
    os_lock(slots);
    ++*counter;
    os_unlock(slots,0);
}
static HttpStats snapshot(int state) {
    I now=os_time();
    HttpStats s=stats;
    s.active=connections;
    s.state=state;
    s.uptime_ms=now-started_at;
    s.drain_ms=state==RUNNING ? 0 : now-draining_at;
    return s;
}
static void write_stats(HttpStats s) {
    static const char *states[]={"running","draining","graceful","timeout"};
    Diagnostic d;
    d.n=0;
    note(&d,"{\"event\":\"gora.http\",\"state\":\"");
    note(&d,states[s.state]);
    note(&d,"\",\"pid\":");
    note_number(&d,os_pid());
#define FIELD(key) note(&d,",\"" #key "\":"); note_number(&d,s.key)
    FIELD(uptime_ms);
    FIELD(limit);
    FIELD(active);
    FIELD(peak);
    FIELD(admitted);
    FIELD(completed);
    FIELD(overload_rejected);
    FIELD(start_failures);
    FIELD(shutdown_rejected);
    FIELD(read_timeouts);
    FIELD(write_timeouts);
    FIELD(request_timeouts);
    FIELD(drain_active);
    FIELD(drain_ms);
#undef FIELD
    note(&d,"}");
    write_diagnostic(&d);
}
// Use a separate wakeup gate so returning a slot never wakes the reporter.
// No I/O under either lock and no per-request event queue.
static void report_stats(void *unused) {
    (void)unused;
    for (;;) {
        os_lock(report_gate);
        if (!report_now) os_wait_slot(report_gate,1000);
        os_unlock(report_gate,0);
        os_lock(slots);
        HttpStats s=terminal.state ? terminal : snapshot(stats.state);
        os_unlock(slots,0);
        write_stats(s);
        if (s.state>=GRACEFUL) {
            os_lock(slots);
            reported=1;
            os_unlock(slots,0);
            return;
        }
    }
}
static void start_stats(int limit) {
    started_at=os_time();
    stats.limit=limit;
    report_gate=os_gate();
    if (!report_gate || !os_thread(report_stats,0))
        fault("[R004] ","resource limit exceeded: HTTP stats worker");
}
// Called holding slots. Freeze the exact outcome even if a worker finishes
// while the timeout is being reported. A blocked stderr must not delay exit.
static int finish_stats(int state) {
    if (!report_gate) return 1;
    terminal=snapshot(state);
    os_lock(report_gate);
    report_now=1;
    os_unlock(report_gate,0);
    I end=os_time()+100;
    while (!reported) {
        I left=end-os_time();
        if (left<=0) return 0;
        os_wait_slot(slots,(int)left);
    }
    // A forced exit may still have workers using the enabled flag. Leave
    // both gates to the OS on that path, as for the outstanding requests.
    if (state==GRACEFUL) {
        os_lock(report_gate);
        os_unlock(report_gate,1);
    }
    return 1;
}
