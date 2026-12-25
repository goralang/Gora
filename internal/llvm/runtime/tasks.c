// A request owns one heap, gate and deadline. Tasks run on system threads,
// yielding the heap on a rendezvous or a scheduling point. The listener
// has a separate gate. The last task owns teardown, even after failure.
extern I os_time(void),os_listen(int,int),os_accept(I);
extern int os_stopping(void);
extern void os_disconnect(I);
extern void os_pause(void),os_busy(I),os_finish(I);
extern int os_recv(I,void *,int,int),os_send(I,const void *,int,int),os_gone(I);
extern int os_thread(void (*)(void *),void *);
extern void os_done(void) __attribute__((noreturn));
extern void *os_gate(void);
extern void os_wait_slot(void *,int);
extern void os_wait(void *,int),os_lock(void *),os_unlock(void *,int);

typedef struct Request Request;
typedef struct {
    Request *owner;
    void (*run)(void);
    V values[];
} Task;
typedef struct {
    int status;
    const char *type;
    const void *data;
    I size;
} Reply;
typedef struct {
    const char *host,*size,*encoding,*expect,*origin,*method,*headers,*range;
    int if_range;
} Headers;
struct Request {
    Heap heap;
    void *gate;
    I fd,start,deadline;
    int random_bytes,logs;
    int workers,active,cancelled,concurrent,reading,changed;
    int pos,end,overhead,continued,chunked;
    I content;
    Byte buf[8192];
    Headers headers;
    char *method,*target,*redirect;
    V path,params,raw_body,body,strict_body;
    Node *extra;
    Reply reply;
};
static _Thread_local Request *current;
static _Thread_local Task *actor;
static _Thread_local V pending;
static void finish(int status);
static void reject(int status) __attribute__((noreturn));
static void reject(int status) {
    finish(status);
    os_done();
}
API void request_abort(void) { if (current) reject(500); }
static void *scratch(I n) {
    Node *owner=node(fresh(STRING));
    owner->bytes=resize(0,n);
    return owner->bytes;
}
static void timeout_error(void);
static void check_request(void) {
    Request *r=current;
    if (r->cancelled) reject(0);
    if (r->concurrent && os_time()>=r->deadline) timeout_error();
}
static void tick(void) {
    Request *r=current;
    check_request();
    if (r->concurrent && r->active>1 && ((shared->iterations+shared->calls)&255)==0) {
        os_unlock(r->gate,0);
        os_lock(r->gate);
        if (r->cancelled) reject(0);
    }
}
API void request_call(void) {
    if (shared) {
        if (++shared->calls>100000) fault("[R004] ","resource limit exceeded: calls");
        tick();
    }
}
API V request_value(void) { return retain(current->params); }
API I task_begin(void *fn,I count) {
    Request *r=current;
    check(r && !actor);
    if (r->workers>=64) fault("[R004] ","resource limit exceeded: tasks");
    tick();
    I n=sizeof(Task)+count*sizeof(V);
    spend(n);
    Task *t=scratch(n);
    t->owner=r;
    t->run=fn;
    return (I)t;
}
API void task_save(I id,I i,V value) { ((Task *)id)->values[i]=value; }
API V task_take(I i) { return actor->values[i]; }
static void execute(void *ptr) {
    actor=ptr;
    current=actor->owner;
    os_lock(current->gate);
    shared=&current->heap;
    if (!current->cancelled) actor->run();
    finish(0);
}
API void task_start(I id) {
    if (!os_thread(execute,(void *)id)) fault("[R004] ","resource limit exceeded: worker thread");
    ++current->workers;
    ++current->active;
}

typedef struct Offer Offer;
struct Offer { Offer *next; V value; int taken; };
typedef struct { Offer *first,*last; int closed; } Pipe;
API V channel(void) {
    check(current!=0);
    spend(sizeof(Pipe));
    V v=fresh(CHANNEL);
    node(v)->bytes=resize(0,sizeof(Pipe));
    *(Pipe *)node(v)->bytes=(Pipe){0};
    return v;
}
static Pipe *pipe_of(V v) { return (Pipe *)get(v,CHANNEL)->bytes; }
static void wait_for_change(void) {
    Request *r=current;
    // The caller just tested the channel under this lock. A scheduling
    // yield here could let a peer notify us before the atomic wait.
    check_request();
    if (!actor && os_gone(r->fd)) reject(-1);
    int changed=r->changed;
    r->changed=0;
    os_wait(r->gate,changed);
    check_request();
}
API void channel_close(V v) {
    pipe_of(v)->closed=1;
    current->changed=1;
    drop(v);
}
API void channel_send(V v,V value) {
    Pipe *p=pipe_of(v);
    if (p->closed) fault("[R005] ","send on closed channel");
    // The heap also owns a blocked offer if cancellation unwinds its thread.
    // Ownership of value moves exactly once, when the receiver accepts it.
    Node *owner=node(fresh(STRING));
    owner->bytes=resize(0,sizeof(Offer));
    Offer *offer=(Offer *)owner->bytes;
    *offer=(Offer){.value=value};
    if (p->last) p->last->next=offer;
    else p->first=offer;
    p->last=offer;
    current->changed=1;
    while (!offer->taken) {
        if (p->closed) fault("[R005] ","send on closed channel");
        wait_for_change();
    }
    destroy(owner);
    drop(v);
}
static I channel_next(V v) {
    Pipe *p=pipe_of(v);
    while (!p->first && !p->closed) wait_for_change();
    if (p->closed) return 0;
    Offer *offer=p->first;
    if (!(p->first=offer->next)) p->last=0;
    pending=offer->value;
    offer->taken=1;
    current->changed=1;
    return 1;
}
static V channel_item(void) { return pending; }
API V receive(V v) {
    if (!channel_next(v)) fault("[R005] ","receive on closed channel");
    drop(v);
    return channel_item();
}
