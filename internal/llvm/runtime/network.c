// OS boundary for the service runtime. Sockets cross it as signed i64.
// POSIX thread IDs and Windows HANDLEs stay inside this compilation unit.
#ifdef WINDOWS
typedef I Socket;
typedef int Count;
#define V6 23
#define LEVEL 65535
#define REUSE (-5)
#define RECEIVE 4102
#define SEND 4101
extern int WSAStartup(unsigned short,void *);
extern int closesocket(Socket);
extern int WSAPoll(void *,D,int);
extern int ioctlsocket(Socket,int,D *);
extern int SetConsoleCtrlHandler(int (*)(D),int);
extern D WaitForSingleObject(void *,D);
extern char *getenv(const char *);
extern U GetTickCount64(void);
extern void Sleep(D);
extern void *CreateThread(void *,U,D (*)(void *),void *,D,D *);
extern void ExitThread(D) __attribute__((noreturn));
extern void AcquireSRWLockExclusive(void *);
extern void ReleaseSRWLockExclusive(void *);
extern int SleepConditionVariableSRW(void *,void *,D,D);
extern void WakeAllConditionVariable(void *);
#define START D
#else
typedef int Socket;
typedef I Count;
#ifdef DARWIN
#define NONBLOCK 4
#define V6 30
#define LEVEL 65535
#define REUSE 4
#define RECEIVE 4102
#define SEND 4101
#define MONOTONIC 6
#else
#define NONBLOCK 2048
#define V6 10
#define LEVEL 1
#define REUSE 2
#define RECEIVE 20
#define SEND 21
#define MONOTONIC 1
#endif
extern void (*signal(int,void (*)(int)))(int);
extern int fcntl(int,int,...);
#ifdef DARWIN
extern int *__error(void);
static int interrupted(void) { return *__error()==4; } // EINTR
#else
extern int *__errno_location(void);
static int interrupted(void) { return *__errno_location()==4; }
#endif
extern int poll(void *,U,int);
extern int clock_gettime(int,I *);
extern int usleep(unsigned);
extern int pthread_create(U *,void *,void *(*)(void *),void *);
extern int pthread_detach(U);
extern void pthread_exit(void *) __attribute__((noreturn));
extern int pthread_mutex_init(void *,void *);
extern int pthread_mutex_lock(void *);
extern int pthread_mutex_unlock(void *);
extern int pthread_mutex_destroy(void *);
extern int pthread_cond_init(void *,void *);
extern int pthread_cond_timedwait(void *,void *,I *);
extern int pthread_cond_broadcast(void *);
extern int pthread_cond_destroy(void *);
#define START void *
#endif
extern Socket socket(int,int,int);
extern int setsockopt(Socket,int,int,const void *,int);
extern int bind(Socket,const void *,int);
extern int listen(Socket,int);
extern Socket accept(Socket,void *,void *);
extern Count recv(Socket,void *,Count,int);
extern Count send(Socket,const void *,Count,int);
extern int shutdown(Socket,int);

I os_pid(void) {
#ifdef WINDOWS
    return GetCurrentProcessId();
#else
    extern int getpid(void);
    return getpid();
#endif
}
I os_time(void) {
#ifdef WINDOWS
    return GetTickCount64();
#else
    I ts[2]={0};
    if (clock_gettime(MONOTONIC,ts)) return -1;
    return ts[0]*1000+ts[1]/1000000;
#endif
}
void os_pause(void) {
#ifdef WINDOWS
    Sleep(5);
#else
    usleep(5000);
#endif
}
void os_disconnect(I fd) {
#ifdef WINDOWS
    closesocket(fd);
#else
    close(fd);
#endif
}
static int timeout(Socket fd,int key,int ms) {
#ifdef WINDOWS
    return setsockopt(fd,LEVEL,key,&ms,sizeof ms);
#else
    I tv[]={ms/1000,(ms%1000)*1000};
    return setsockopt(fd,LEVEL,key,tv,sizeof tv);
#endif
}
// Only the listener owns the listening socket. Signal and console callbacks
// publish a flag without taking a lock, allocating or closing a descriptor.
static int stopping;
static void stop_http(int sig) {
    (void)sig;
    __atomic_store_n(&stopping,1,__ATOMIC_RELAXED);
}
#ifdef WINDOWS
static void *stop_event;
static int console_stop(D type) {
    if (type>1) return 0; // Ctrl+C or Ctrl+Break
    stop_http(0);
    return 1;
}
static int install_stop(void) {
    // An inherited event also works for a supervisor without a console.
    const char *s=getenv("GORA_HTTP_STOP_HANDLE");
    if (s) {
        U id=0;
        for (;*s;++s) {
            if (*s<'0' || *s>'9' || id>429496729) return 0;
            id=id*10+(*s-'0');
        }
        if (!id || id>4294967295u) return 0;
        stop_event=(void *)id;
        if (WaitForSingleObject(stop_event,0)==0xffffffffu) return 0;
    }
    // A detached service can have no console at all (ERROR_INVALID_HANDLE).
    return SetConsoleCtrlHandler(console_stop,1) || stop_event || GetLastError()==6;
}
#else
static int install_stop(void) {
    return signal(2,stop_http)!=(void (*)(int))-1 && signal(15,stop_http)!=(void (*)(int))-1;
}
#endif
int os_stopping(void) {
#ifdef WINDOWS
    if (stop_event && WaitForSingleObject(stop_event,0)==0) stop_http(0);
#endif
    return __atomic_load_n(&stopping,__ATOMIC_RELAXED);
}
static int nonblocking(Socket fd,int enabled) {
#ifdef WINDOWS
    D value=enabled;
    return ioctlsocket(fd,(int)0x8004667e,&value);
#else
    int flags=fcntl(fd,3); // F_GETFL, F_SETFL
    return flags<0 || fcntl(fd,4,enabled ? flags|NONBLOCK : flags&~NONBLOCK);
#endif
}
I os_listen(int port,int local) {
    if (!install_stop()) return -1;
#ifdef WINDOWS
    U data[64];
    if (WSAStartup(514,data)) return -1;
#else
    signal(13,(void (*)(int))1); // SIGPIPE
#endif
    for (int family=local?2:V6;family;family=family==V6?2:0) {
        Socket fd=socket(family,1,6);
        if (fd==-1) continue;
        int one=1,zero=0,n=family==V6?28:16;
        Byte addr[28]={0};
#ifdef DARWIN
        addr[0]=n; addr[1]=family;
#else
        addr[0]=family;
#endif
        if (local) { addr[4]=127; addr[7]=1; }
        addr[2]=port>>8; addr[3]=port;
        if (!setsockopt(fd,LEVEL,REUSE,&one,4) &&
            (family!=V6 || !setsockopt(fd,41,V6==10?26:27,&zero,4)) &&
            !nonblocking(fd,1) && !bind(fd,addr,n) && !listen(fd,128)) return fd;
        os_disconnect(fd);
    }
    return -1;
}
I os_accept(I listener) {
    // A peer can disappear between poll and accept. Only the listener is
    // nonblocking. On idle servers recheck the stop flag every 50 ms.
#ifdef WINDOWS
    struct { Socket fd; short events,result; } p={listener,256,0};
    int ready=WSAPoll(&p,1,50);
#else
    struct { Socket fd; short events,result; } p={(int)listener,1,0};
    int ready=poll(&p,1,50);
#endif
    if (!ready || os_stopping()) return -2;
    if (ready<0) return -1;
    Socket fd=accept(listener,0,0);
#if defined(WINDOWS) || defined(DARWIN)
    if (fd!=-1 && nonblocking(fd,0)) { os_disconnect(fd); return -1; }
#endif
    return fd;
}
#ifdef WINDOWS
static int windows_readable(I fd,int ms) {
    struct { Socket fd; short events,result; } p={fd,256,0};
    if (WSAPoll(&p,1,ms)<=0) return 0;
    if (p.result & 7) return -1;
    return 1;
}
#endif
static int readable(I fd) {
#ifdef WINDOWS
    return windows_readable(fd,0);
#else
    struct { Socket fd; short events,result; } p={(int)fd,1,0};
    if (poll(&p,1,0)<=0) return 0;
    if (p.result & 56) return -1;
    return 1;
#endif
}
int os_gone(I fd) {
    Byte b;
    int ready=readable(fd);
    if (ready<=0) return ready<0;
    return recv(fd,&b,1,2)==0;
}
int os_recv(I fd,void *buf,int n,int ms) {
    if (timeout(fd,RECEIVE,ms)) return -1;
    int received=recv(fd,buf,n,0);
#ifndef WINDOWS
    if (received<0 && interrupted()) return -2;
#endif
    return received;
}
int os_send(I fd,const void *buf,int n,int ms) {
    if (timeout(fd,SEND,ms)) return -1;
    int sent=send(fd,buf,n,0);
#ifndef WINDOWS
    if (sent<0 && interrupted()) return -2;
#endif
    return sent;
}
// Do not allocate a request or wait for a complete upload on the listener.
// Bound both the bytes drained and the time spent closing each socket.
void os_busy(I fd) {
    static const char reply[]="HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\n"
                              "Retry-After: 1\r\nContent-Length: 0\r\n\r\n";
    int n=sizeof(reply)-1;
#ifdef WINDOWS
    // Avoid racing the client's first send on a freshly accepted socket.
    windows_readable(fd,2);
#endif
    I end=os_time()+20;
    for (int pos=0;pos<n;) {
        int left=(int)(end-os_time());
        if (left<=0) break;
        int sent=os_send(fd,reply+pos,n-pos,left);
        if (sent<=0) break;
        pos+=sent;
    }
    shutdown(fd,1);
    Byte buf[8192];
#ifdef WINDOWS
    // A request can still be in flight after accept. Closing Winsock before
    // it arrives can reset the connection and discard the queued 503.
    end=os_time()+20;
    for (int i=0;i<8;++i) {
        int left=(int)(end-os_time());
        if (left<=0 || windows_readable(fd,left)<=0) break;
        if (os_recv(fd,buf,sizeof buf,1)<=0) break;
    }
#else
    for (int i=0;i<8 && readable(fd)>0;++i)
        if (os_recv(fd,buf,sizeof buf,1)<=0) break;
#endif
    os_disconnect(fd);
}
void os_finish(I fd) {
    shutdown(fd,1);
    Byte buf[8192];
    I end=os_time()+200;
    if (!timeout(fd,RECEIVE,200))
        for (int i=0;i<256 && os_time()<end;++i)
            if (recv(fd,buf,sizeof buf,0)<=0) break;
    os_disconnect(fd);
}

typedef struct { void (*fn)(void *); void *arg; } Start;
static START start_thread(void *ptr) {
    Start s=*(Start *)ptr;
    free(ptr);
    s.fn(s.arg);
    return 0;
}
int os_thread(void (*fn)(void *),void *arg) {
    Start *s=malloc(sizeof(Start));
    if (!s) return 0;
    *s=(Start){fn,arg};
#ifdef WINDOWS
    void *h=CreateThread(0,0,start_thread,s,0,0);
    if (h) { CloseHandle(h); return 1; }
#else
    U id;
    if (!pthread_create(&id,0,start_thread,s)) { pthread_detach(id); return 1; }
#endif
    free(s);
    return 0;
}
void os_done(void) {
#ifdef WINDOWS
    ExitThread(0);
#else
    pthread_exit(0);
#endif
}

// Opaque, aligned storage for one mutex and one condition variable.
// Each fits in 128 bytes on the six supported 64-bit ABIs.
typedef struct { U mutex[16],cond[16]; } Gate;
void *os_gate(void) {
    Gate *g=malloc(sizeof(Gate));
    if (!g) return 0;
    *g=(Gate){0};
#ifndef WINDOWS
    if (pthread_mutex_init(g->mutex,0)) { free(g); return 0; }
    if (pthread_cond_init(g->cond,0)) {
        pthread_mutex_destroy(g->mutex); free(g); return 0;
    }
#endif
    return g;
}
void os_lock(Gate *g) {
#ifdef WINDOWS
    AcquireSRWLockExclusive(g->mutex);
#else
    pthread_mutex_lock(g->mutex);
#endif
}
static void wait_ms(Gate *g,int ms) {
#ifdef WINDOWS
    SleepConditionVariableSRW(g->cond,g->mutex,ms,0);
#else
    I ts[2];
    clock_gettime(0,ts);
    if ((ts[1]+=ms*1000000)>=1000000000) { ++ts[0]; ts[1]-=1000000000; }
    pthread_cond_timedwait(g->cond,g->mutex,ts);
#endif
}
void os_wait_slot(Gate *g,int ms) { wait_ms(g,ms); }
void os_wait(Gate *g,int changed) {
#ifdef WINDOWS
    if (changed) WakeAllConditionVariable(g->cond);
#else
    if (changed) pthread_cond_broadcast(g->cond);
#endif
    wait_ms(g,50);
}
void os_unlock(Gate *g,int dispose) {
#ifdef WINDOWS
    WakeAllConditionVariable(g->cond);
    ReleaseSRWLockExclusive(g->mutex);
#else
    pthread_cond_broadcast(g->cond);
    pthread_mutex_unlock(g->mutex);
    if (dispose) {
        pthread_cond_destroy(g->cond);
        pthread_mutex_destroy(g->mutex);
    }
#endif
    if (dispose) free(g);
}
