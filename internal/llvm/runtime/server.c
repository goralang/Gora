// The compiler rejects ambiguous routes. A literal segment wins over
// a path binding, and a matching handler wins over an asset mount.
static Route *resolve(Request *r,const char *method,int *allow,int *slash) {
    int get=same(method,"GET") || same(method,"HEAD"),post=same(method,"POST");
    Node *path=node(r->path);
    Route *best=0;
    for (Route *p=routes;p;p=p->next) {
        Node *parts=node(p->parts);
        if (parts->len>path->len || (p->handler && parts->len!=path->len)) continue;
        I i=0;
        for (;i<parts->len;++i) {
            Node *part=node(parts->items[i]),*value=node(path->items[i]);
            if (!value->len || !part->len || (part->bytes[0]!='{' && compare(part,value))) break;
        }
        if (i<parts->len) continue;
        if (!p->handler && path->len==i) { *slash=get; continue; }
        *allow|=p->post?2:1;
        if ((p->post?post:get) && (!best || best->score<p->score)) best=p;
    }
    return best;
}
static int cors(Request *r) {
    Headers *h=&r->headers;
    extra("Vary: Origin\r\n");
    int ok=h->origin && lookup(origins,node(name_of(h->origin)))>=0;
    if (same(r->method,"OPTIONS")) {
        extra("Vary: Access-Control-Request-Method\r\nVary: Access-Control-Request-Headers\r\n");
        if (h->origin && h->method) {
            int allow=0,slash=0;
            if (!ok || r->redirect || (h->headers && !*h->headers) ||
                !resolve(r,h->method,&allow,&slash)) {
                response(403,0,0,0);
                return 1;
            }
            extra("Access-Control-Allow-Origin: "); extra(h->origin);
            extra("\r\nAccess-Control-Allow-Methods: "); extra(h->method); extra("\r\n");
            if (h->headers) extra("Access-Control-Allow-Headers: Content-Type\r\n");
            response(204,0,0,0);
            return 1;
        }
    }
    if (ok) { extra("Access-Control-Allow-Origin: "); extra(h->origin); extra("\r\n"); }
    return 0;
}
static void redirect(Request *r) {
    static const char hex[]="0123456789ABCDEF";
    Node *out=node(name_of("<a href=\""));
    extra("Location: ");
    for (Byte *p=(Byte *)r->redirect;*p;++p) {
        if (*p<128) byte(r->extra,*p);
        else {
            byte(r->extra,'%'); byte(r->extra,hex[*p>>4]); byte(r->extra,hex[*p&15]);
        }
        switch (*p) {
        case '&': write_text(out,"&amp;"); break;
        case '<': write_text(out,"&lt;"); break;
        case '>': write_text(out,"&gt;"); break;
        case '"': write_text(out,"&#34;"); break;
        case '\'': write_text(out,"&#39;"); break;
        default: byte(out,*p);
        }
    }
    extra("\r\n");
    write_text(out,"\">Temporary Redirect</a>.\n\n");
    if (same(r->method,"GET") || same(r->method,"HEAD")) response(307,HTML_TYPE,out->bytes,out->len);
    else response(307,0,0,0);
}
static void dispatch(Request *r) {
    if (origins && cors(r)) return;
    int allow=0,slash=0;
    Route *p=resolve(r,r->method,&allow,&slash);
    if (!p && slash && !r->redirect) r->redirect=normalize(r->target,1);
    if (r->redirect) { redirect(r); return; }
    if (!p) {
        extra("X-Content-Type-Options: nosniff\r\n");
        if (!allow) { missing(); return; }
        extra("Allow: ");
        extra(allow==3?"GET, HEAD, POST":allow==1?"GET, HEAD":"POST");
        extra("\r\n");
        plain(405,"Method Not Allowed\n");
        return;
    }
    if (!p->handler) { serve_file(p); return; }
    r->concurrent=p->concurrent;
    r->deadline=os_time()+5000;
    r->params=fresh(REQUEST);
    Node *parts=node(p->parts);
    for (I i=0;i<parts->len;++i) {
        Node *key=node(parts->items[i]);
        if (key->bytes[0]=='{')
            set_key(node(r->params),part(key,1,key->len-1),retain(node(r->path)->items[i]));
    }
    p->handler();
}
API void fixed(I status,const char *type,const char *body,I n) { response(status,type,body,n); }
API void answer(I status,V value) {
    type_check(value.tag==OBJECT || value.tag==RECORD || value.tag==INPUT);
    Node *body=node(fresh(STRING));
    display(body,value,1,0);
    drop(value);
    response(status,JSON_TYPE,body->bytes,body->len);
}
API void view(I status,const char *pattern,I n,V fields) {
    type_check(fields.tag==OBJECT);
    fields.tag=DICT;
    V result=data_render_html(literal(pattern,n),fields);
    type_check(success(result));
    Node *body=text(payload(result));
    spend(body->len);
    response(status,HTML_TYPE,body->bytes,body->len);
}

static const char *reason(int status) {
    switch (status) {
    case 200: return "OK";
    case 201: return "Created";
    case 202: return "Accepted";
    case 206: return "Partial Content";
    case 204: return "No Content";
    case 301: return "Moved Permanently";
    case 302: return "Found";
    case 307: return "Temporary Redirect";
    case 400: return "Bad Request";
    case 401: return "Unauthorized";
    case 403: return "Forbidden";
    case 404: return "Not Found";
    case 405: return "Method Not Allowed";
    case 408: return "Request Timeout";
    case 409: return "Conflict";
    case 413: return "Request Entity Too Large";
    case 416: return "Range Not Satisfiable";
    case 417: return "Expectation Failed";
    case 422: return "Unprocessable Entity";
    case 429: return "Too Many Requests";
    case 431: return "Request Header Fields Too Large";
    case 500: return "Internal Server Error";
    case 503: return "Service Unavailable";
    case 504: return "Gateway Timeout";
    case 505: return "HTTP Version Not Supported";
    default: return "";
    }
}
static Reply failure(int status,int reading) {
    const char *type=JSON_TYPE,*body;
    if (status==400 && reading) body="{\"error\":\"invalid JSON object or field\"}";
    else if (status==413) body="{\"error\":\"request body too large\"}";
    else if (status==504) body="{\"error\":\"channel timeout\"}";
    else if (status==500) body="{\"error\":\"internal server error\"}";
    else { type=TEXT_TYPE; body=reason(status); }
    return (Reply){status,type,body,length(body)};
}
static void deliver(Request *r) {
    Reply reply=r->reply;
    Node *out=node(name_of("HTTP/1.1 "));
    decimal(out,reply.status); byte(out,' '); write_text(out,reason(reply.status));
    write_text(out,"\r\nConnection: close\r\n");
    if (reply.type) {
        write_text(out,"Content-Type: "); write_text(out,reply.type); write_text(out,"\r\n");
    }
    if (reply.status!=204) {
        write_text(out,"Content-Length: "); decimal(out,reply.size); write_text(out,"\r\n");
    }
    if (r->extra) add(out,r->extra->bytes,r->extra->len);
    write_text(out,"\r\n");
    I end=os_time()+15000;
    if (write_all(r,out->bytes,out->len,end) && (!r->method || !same(r->method,"HEAD")))
        write_all(r,reply.data,reply.size,end);
}
// At most one accepted socket waits outside the active request budget.
// Share a grace period across consecutive rejections, not one per client.
static int setting(const char *name,int fallback,int max,const char *error) {
    const char *s=getenv(name);
    if (!s) return fallback;
    int n=0;
    for (;*s;++s) {
        if (*s<'0' || *s>'9') break;
        n=10*n+(*s-'0');
        if (n>max) break;
    }
    if (*s || !n) fault("[R005] ",error);
    return n;
}
static int reserve_slot(int limit,I *until) {
    os_lock(slots);
    while (connections>=limit && !os_stopping()) {
        I now=os_time();
        if (!*until) *until=now+250;
        if (now>=*until) {
            if (report_gate) ++stats.overload_rejected;
            os_unlock(slots,0);
            return 0;
        }
        os_wait_slot(slots,*until-now>25 ? 25 : (int)(*until-now));
    }
    if (os_stopping()) { os_unlock(slots,0); return -1; }
    ++connections;
    if (report_gate) {
        ++stats.admitted;
        if (connections>stats.peak) stats.peak=connections;
    }
    *until=0;
    os_unlock(slots,0);
    return 1;
}
static void release_slot(int failed_start) {
    os_lock(slots);
    --connections;
    if (report_gate) {
        if (failed_start) ++stats.start_failures;
        else ++stats.completed;
    }
    os_unlock(slots,0);
}
static void finish(int status) {
    Request *r=current;
    // Only runtime rejections carry a status here. An application's own
    // 408, 503 or 504 is a normal reply, never a timeout or busy rejection.
    if (status==408) count_timeout(&stats.read_timeouts);
    if (status==504) count_timeout(&stats.request_timeouts);
    if (status && !r->cancelled) r->reply=failure(status,r->reading);
    if (status || !actor) r->cancelled=1;
    int last=!--r->active;
    os_unlock(r->gate,last);
    if (last) {
        if (r->reply.status>0) deliver(r);
        cleanup();
        os_finish(r->fd);
        free(r);
        release_slot(0);
    }
    current=0; shared=0;
}
static void handle(void *ptr) {
    Request *r=ptr;
    current=r;
    shared=&r->heap;
    os_lock(r->gate);
    r->extra=node(fresh(STRING));
    parse(r);
    dispatch(r);
    finish(0);
}
extern void _exit(int) __attribute__((noreturn));
static void shutdown_error(void *unused) {
    (void)unused;
    static const char message[]="[R004] resource limit exceeded: HTTP shutdown deadline\n";
    stream(2,(const Byte *)message,sizeof(message)-1);
    _exit(1);
}
static void drain(I listener,I pending_fd,int grace) {
    I start=os_time(),end=start+grace;
    if (report_gate) {
        os_lock(slots);
        stats.state=DRAINING;
        draining_at=start;
        stats.drain_active=connections;
        stats.shutdown_rejected=pending_fd!=-1;
        os_unlock(slots,0);
    }
    os_disconnect(listener);
    if (pending_fd!=-1) os_busy(pending_fd);
    os_lock(slots);
    // Worker threads return their slots only after the last task finishes
    // writing and closing. Never free a worker's heap or socket from here.
    while (connections) {
        I left=end-os_time();
        if (left<=0) {
            finish_stats(TIMED_OUT);
            os_unlock(slots,0);
            // A full stderr pipe must not hold the process open indefinitely.
            if (os_thread(shutdown_error,0))
                for (int i=0;i<10;++i) os_pause();
            _exit(1);
        }
        os_wait_slot(slots,left>250 ? 250 : (int)left);
    }
    if (!finish_logs() || !finish_stats(GRACEFUL)) _exit(0);
    os_unlock(slots,1);
    cleanup();
}
static void listen_http(I port,int local) {
    locate(0,0,0);
    int limit=setting("GORA_HTTP_CONNECTIONS",12,32,
                      "GORA_HTTP_CONNECTIONS must be an integer from 1 to 32");
    int grace=setting("GORA_HTTP_SHUTDOWN_MS",5000,30000,
                      "GORA_HTTP_SHUTDOWN_MS must be an integer from 1 to 30000");
    int observe=stats_enabled();
    I until=0;
    I listener=os_listen(port,local);
    check(listener!=-1);
    slots=os_gate();
    check(slots!=0);
    if (observe) start_stats(limit);
    if (local) {
        char *ready=os_arg(1);
        check(ready && !os_replace(ready,(const Byte *)"ready",5));
        free(ready);
    }
    // All globals and their children become read-only before publication.
    for (Node *p=live;p;p=p->next) {
        // Only indexed writes to a nonempty array leave its tag unknown.
        // Resolve those once, while the startup thread still owns the heap.
        if (p->element_tag<0) {
            I tag=p->items[0].tag;
            for (I i=1;i<p->len;++i) {
                if (!same_element_type(p->items[0],p->items[i])) { tag=0; break; }
            }
            p->element_tag=tag;
        }
        p->refs=-1;
    }
    while (!os_stopping()) {
        I fd=os_accept(listener);
        if (fd==-2) continue;
        if (fd==-1) { os_pause(); continue; }
        int admitted=reserve_slot(limit,&until);
        if (admitted<0) { drain(listener,fd,grace); return; }
        if (!admitted) { os_busy(fd); continue; }
        Request *r=malloc(sizeof(Request));
        if (!r) { os_busy(fd); release_slot(1); continue; }
        *r=(Request){.gate=os_gate(),.fd=fd,.start=os_time(),.active=1,.overhead=65536};
        if (!r->gate || !os_thread(handle,r)) {
            if (r->gate) { os_lock(r->gate); os_unlock(r->gate,1); }
            free(r);
            os_busy(fd);
            release_slot(1);
        }
    }
    drain(listener,-1,grace);
}
API void serve(I port) { listen_http(port,0); }
API void serve_dev(I port) { listen_http(port,1); }
