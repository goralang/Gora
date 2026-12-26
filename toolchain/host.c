// Host ABI for the Gora driver. Only gorac links this object. Paths and
// arguments cross the boundary as UTF-8, never as shell command fragments.
#ifdef __linux__
#define _GNU_SOURCE
#endif
#define _DARWIN_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#define _XOPEN_SOURCE 700
#ifdef __linux__
#include <sys/statvfs.h>
#endif
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <signal.h>
#include <sys/stat.h>
#include <time.h>
#include <setjmp.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <io.h>
#define PLATFORM "windows"
typedef HANDLE Process;
#else
#include <unistd.h>
#include <poll.h>
#include <fcntl.h>
#include <sys/wait.h>
#ifdef __APPLE__
#include <mach-o/dyld.h>
#define PLATFORM "darwin"
#else
#define PLATFORM "linux"
#endif
typedef pid_t Process;
#endif
#if defined(__aarch64__) || defined(_M_ARM64)
#define CPU "arm64"
#else
#define CPU "amd64"
#endif

#define CAP 65536
static char self[CAP], workspace[CAP], result[CAP];
static Process servers[2];
// A JSON report reserves stdout for the driver. Only inherited streams
// change. Explicit compiler and workspace capture files stay separate.
static int reporting;
static volatile sig_atomic_t cancelled;

static const char *number(int n) {
    snprintf(result, sizeof result, "%d", n);
    return result;
}
static int join(char *out, const char *dir, const char *name) {
    int n = snprintf(out, CAP, "%s/%s", dir, name);
    return n > 0 && n < CAP;
}
static char *last_separator(char *s) {
    char *p = strrchr(s, '/');
#ifdef _WIN32
    char *q = strrchr(s, '\\');
    if (q && (!p || q > p)) p = q;
#endif
    return p;
}

#ifdef _WIN32
static wchar_t *wide(const char *s) {
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s, -1, NULL, 0);
    if (!n) return NULL;
    wchar_t *w = calloc(n, sizeof *w);
    if (w) MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s, -1, w, n);
    return w;
}
static int utf8(char *s, const wchar_t *w) {
    return WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w, -1, s, CAP, NULL, NULL);
}
static BOOL WINAPI control(DWORD type) {
    if (type != CTRL_C_EVENT && type != CTRL_BREAK_EVENT) return FALSE;
    cancelled = 1;
    return TRUE;
}
static void init(void) {
    static wchar_t name[32768];
    if (GetModuleFileNameW(NULL, name, 32768) < 32768) utf8(self, name);
    SetConsoleCtrlHandler(control, TRUE);
}
static FILE *input(const char *path) {
    wchar_t *w = wide(path);
    FILE *f = w ? _wfopen(w, L"rb") : NULL;
    free(w);
    return f;
}
static int identity(const char *s, uint64_t id[2]) {
    wchar_t *w = wide(s);
    if (!w) return -1;
    DWORD attrs = GetFileAttributesW(w);
    int kind = 0;
    if (attrs != INVALID_FILE_ATTRIBUTES) {
        kind = -1;
        if (!(attrs & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT))) {
            HANDLE h = CreateFileW(w, 0, 7, NULL, OPEN_EXISTING, 0, NULL);
            BY_HANDLE_FILE_INFORMATION st;
            if (h != INVALID_HANDLE_VALUE) {
                if (GetFileInformationByHandle(h, &st)) {
                    id[0] = st.dwVolumeSerialNumber;
                    id[1] = ((uint64_t)st.nFileIndexHigh << 32) | st.nFileIndexLow;
                    kind = 1;
                }
                CloseHandle(h);
            }
        }
    }
    free(w);
    return kind;
}
static int move_file(const char *from, const char *to) {
    wchar_t *a = wide(from), *b = wide(to);
    int ok = a && b && MoveFileExW(a, b, MOVEFILE_REPLACE_EXISTING);
    free(a); free(b);
    return ok;
}
static void erase(const char *path, int dir) {
    wchar_t *w = wide(path);
    if (w) {
        if (dir) RemoveDirectoryW(w);
        else DeleteFileW(w);
    }
    free(w);
}
static int new_dir(const char *base) {
    static wchar_t abs[32768];
    wchar_t *w = wide(base);
    if (!w) return 0;
    DWORD n = GetFullPathNameW(w, 32768, abs, NULL);
    free(w);
    if (!n || n >= 32768 || !utf8(result, abs)) return 0;
    for (int i = 0; i < 128; ++i) {
        char suffix[64];
        snprintf(suffix, sizeof suffix, ".gorac-%lu-%llu-%d", GetCurrentProcessId(), GetTickCount64(), i);
        if (!join(workspace, result, suffix)) break;
        w = wide(workspace);
        int ok = w && CreateDirectoryW(w, NULL);
        free(w);
        if (ok) return 1;
    }
    workspace[0] = 0;
    return 0;
}
static void pause_ms(int ms) { Sleep(ms); }
static uint64_t milliseconds(void) { return GetTickCount64(); }
static int input_closed(void) {
    HANDLE h = GetStdHandle(STD_INPUT_HANDLE);
    DWORD available;
    return GetFileType(h) == FILE_TYPE_PIPE && !PeekNamedPipe(h, NULL, 0, NULL, &available, NULL)
        && GetLastError() == ERROR_BROKEN_PIPE;
}

// Quote each argument for CommandLineToArgvW / the Microsoft CRT, including
// empty strings, quotes and trailing runs of backslashes.
static wchar_t *command(char **args) {
    static wchar_t cmd[32768];
    size_t n = 0;
    for (; *args; ++args) {
        wchar_t *w = wide(*args);
        if (!w || n + 2*wcslen(w) + 4 >= 32768) { free(w); return NULL; }
        if (n) cmd[n++] = L' ';
        cmd[n++] = L'"';
        size_t backslashes = 0;
        for (wchar_t *p = w;; ++p) {
            if (*p == L'\\') { ++backslashes; continue; }
            if (!*p || *p == L'"') backslashes *= 2;
            while (backslashes) { cmd[n++] = L'\\'; --backslashes; }
            if (!*p) break;
            if (*p == L'"') cmd[n++] = L'\\';
            cmd[n++] = *p;
        }
        cmd[n++] = L'"';
        free(w);
    }
    cmd[n] = 0;
    return cmd;
}
static HANDLE redirect(const char *name) {
    SECURITY_ATTRIBUTES sa = {sizeof sa, NULL, TRUE};
    wchar_t *w = wide(name);
    HANDLE h = w ? CreateFileW(w, GENERIC_WRITE, FILE_SHARE_READ, &sa, CREATE_ALWAYS, 0, NULL) : INVALID_HANDLE_VALUE;
    free(w);
    return h;
}
static Process launch_in(char **args, const char *out, const char *err, const char *dir) {
    STARTUPINFOW si = {0};
    PROCESS_INFORMATION pi = {0};
    si.cb = sizeof si;
    wchar_t *cmd = command(args);
    if (!cmd || !**args) return NULL;
    if (out) {
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdOutput = redirect(out);
        si.hStdError = redirect(err);
        si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
    } else if (reporting) {
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
        si.hStdOutput = si.hStdError = GetStdHandle(STD_ERROR_HANDLE);
    }
    static wchar_t cwd[32768];
    wchar_t *w = dir ? wide(dir) : NULL;
    DWORD len = w ? GetFullPathNameW(w, 32768, cwd, NULL) : 0;
    free(w);
    BOOL ok = (!dir || (len && len < 32768)) && (!out || (si.hStdOutput != INVALID_HANDLE_VALUE && si.hStdError != INVALID_HANDLE_VALUE))
        && CreateProcessW(NULL, cmd, NULL, NULL, TRUE, 0, NULL, dir ? cwd : NULL, &si, &pi);
    if (out) { CloseHandle(si.hStdOutput); CloseHandle(si.hStdError); }
    if (!ok) return NULL;
    CloseHandle(pi.hThread);
    return pi.hProcess;
}
static void terminate(Process p) { TerminateProcess(p, 1); }
static int poll_child(Process p) {
    if (WaitForSingleObject(p, 0) == WAIT_TIMEOUT) return -1;
    DWORD exitcode = 1;
    GetExitCodeProcess(p, &exitcode);
    CloseHandle(p);
    return exitcode <= 255 ? (int)exitcode : 1;
}
#else
static void interrupt(int sig) { (void)sig; cancelled = 1; }
static void init(void) {
#ifdef __APPLE__
    char path[CAP];
    uint32_t n = sizeof path;
    if (!_NSGetExecutablePath(path, &n) && !realpath(path, self)) self[0] = 0;
#else
    ssize_t n = readlink("/proc/self/exe", self, CAP-1);
    if (n > 0) self[n] = 0;
#endif
    struct sigaction sa = {0};
    sa.sa_handler = interrupt;
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGTERM, &sa, NULL);
}
static FILE *input(const char *path) { return fopen(path, "rb"); }
static int identity(const char *s, uint64_t id[2]) {
    struct stat st;
    if (lstat(s, &st)) return errno == ENOENT ? 0 : -1;
    if (!S_ISREG(st.st_mode)) return -1;
    id[0] = st.st_dev; id[1] = st.st_ino;
    return 1;
}
static int move_file(const char *from, const char *to) { return !rename(from, to); }
static void erase(const char *path, int dir) {
    if (dir) rmdir(path); else unlink(path);
}
static int new_dir(const char *base) {
    if (!realpath(base, result) || !join(workspace, result, ".gorac-XXXXXX") || !mkdtemp(workspace)) {
        workspace[0] = 0;
        return 0;
    }
    return 1;
}
static void pause_ms(int ms) {
    struct timespec t = {ms/1000, (ms%1000)*1000000L};
    nanosleep(&t, NULL);
}
static uint64_t milliseconds(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}
static int input_closed(void) { return 0; }
static Process launch_in(char **args, const char *out, const char *err, const char *dir) {
    pid_t pid = fork();
    if (pid < 0) return 0;
    if (!pid) {
        if (dir && chdir(dir)) _exit(126);
        if (out && (!freopen(out, "wb", stdout) || !freopen(err, "wb", stderr))) _exit(126);
        if (!out && reporting && dup2(STDERR_FILENO, STDOUT_FILENO) < 0) _exit(126);
        execvp(args[0], args);
        _exit(127);
    }
    return pid;
}
static void terminate(Process p) { kill(p, SIGKILL); }
static int poll_child(Process p) {
    int status;
    pid_t r = waitpid(p, &status, WNOHANG);
    if (r < 0) return errno == EINTR ? -1 : 1;
    if (!r) return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
#endif

static Process launch(char **args, const char *out, const char *err) {
    return launch_in(args, out, err, NULL);
}

static int wait_until(Process p, uint64_t deadline) {
    if (!p) return 127;
    int delay=1;
    for (;;) {
        int n = poll_child(p);
        if (n >= 0) return n;
        if (deadline && milliseconds() >= deadline) {
            terminate(p);
            while (poll_child(p) < 0) pause_ms(1);
            return -1;
        }
        if (cancelled) terminate(p);
        pause_ms(delay);
        if (delay<10) delay++;
    }
}
static int wait_child(Process p) { return wait_until(p, 0); }
// Only HTTP children get a graceful stop. Keep compiler and linker
// cancellation independent of the service's drain budget.
#ifdef _WIN32
static HANDLE events[2];
#endif
static void forget(int slot) {
#ifdef _WIN32
    if (events[slot]) CloseHandle(events[slot]);
    events[slot] = NULL;
#endif
    servers[slot] = 0;
}
static void launch_server(int slot, char **args) {
#ifdef _WIN32
    // An anonymous event per child works without a shared console and
    // cannot accidentally stop the replacement on a different port.
    SECURITY_ATTRIBUTES sa = {sizeof sa, NULL, TRUE};
    HANDLE event = CreateEventW(&sa, TRUE, FALSE, NULL);
    if (!event) return;
    char id[32];
    snprintf(id, sizeof id, "%llu", (unsigned long long)(uintptr_t)event);
    if (!SetEnvironmentVariableA("GORA_HTTP_STOP_HANDLE", id)) { CloseHandle(event); return; }
    events[slot] = event;
#endif
    servers[slot] = launch(args, NULL, NULL);
#ifdef _WIN32
    SetEnvironmentVariableA("GORA_HTTP_STOP_HANDLE", NULL);
    SetHandleInformation(event, HANDLE_FLAG_INHERIT, 0);
    if (!servers[slot]) forget(slot);
#endif
}
static int stop(int slot) {
    Process p = servers[slot];
    if (!p) return 0;
#ifdef _WIN32
    SetEvent(events[slot]);
#else
    kill(p, SIGTERM);
#endif
    // Backstop for a wedged child, beyond the longest runtime deadline.
    uint64_t end = milliseconds() + 32000;
    int code;
    while ((code = poll_child(p)) < 0) {
        if (milliseconds() >= end) {
            terminate(p);
            code = wait_child(p);
            break;
        }
        pause_ms(10);
    }
    forget(slot);
    return code;
}
static int run_server(char **args) {
    launch_server(0, args);
    if (!servers[0]) return 127;
    for (;;) {
        int code = poll_child(servers[0]);
        if (code >= 0) { forget(0); return code; }
        if (cancelled || input_closed()) return stop(0);
        pause_ms(10);
    }
}
// Only the driver creates project and cache directories. Never descend
// through a pre-existing symlink or Windows reparse point.
#ifdef _WIN32
static int directory(const char *path,int fresh) {
    wchar_t *w=wide(path);
    if (!w) return 0;
    int ok=CreateDirectoryW(w,NULL);
    if (!ok && !fresh && GetLastError()==ERROR_ALREADY_EXISTS) {
        DWORD a=GetFileAttributesW(w);
        ok=a!=INVALID_FILE_ATTRIBUTES && (a&FILE_ATTRIBUTE_DIRECTORY) && !(a&FILE_ATTRIBUTE_REPARSE_POINT);
    }
    free(w);
    return ok;
}
static void discard_repo(const char *path) {
    wchar_t *w=wide(path);
    if (!w) return;
    DWORD a=GetFileAttributesW(w);
    if (a==INVALID_FILE_ATTRIBUTES) { free(w); return; }
    if (!(a&FILE_ATTRIBUTE_DIRECTORY)) {
        if (!(a&FILE_ATTRIBUTE_REPARSE_POINT)) SetFileAttributesW(w,FILE_ATTRIBUTE_NORMAL);
        DeleteFileW(w);
    } else {
        wchar_t *pattern=calloc(wcslen(w)+3,sizeof *w);
        if (pattern && !(a&FILE_ATTRIBUTE_REPARSE_POINT)) {
            wcscpy(pattern,w); wcscat(pattern,L"/*");
            WIN32_FIND_DATAW item;
            HANDLE h=FindFirstFileW(pattern,&item);
            if (h!=INVALID_HANDLE_VALUE) {
                char *child=malloc(CAP), *name=malloc(CAP);
                do {
                    if (child && name && utf8(name,item.cFileName) && strcmp(name,".") && strcmp(name,"..")
                        && join(child,path,name)) discard_repo(child);
                } while (FindNextFileW(h,&item));
                free(child); free(name);
                FindClose(h);
            }
        }
        free(pattern);
        RemoveDirectoryW(w);
    }
    free(w);
}
#else
#include <ftw.h>
static int directory(const char *path,int fresh) {
    struct stat st;
    return !mkdir(path,0755) || (!fresh && errno==EEXIST && !lstat(path,&st) && S_ISDIR(st.st_mode));
}
static int discard_item(const char *path,const struct stat *st,int type,struct FTW *info) {
    (void)st; (void)type; (void)info;
    return remove(path);
}
static void discard_repo(const char *path) {
    nftw(path,discard_item,16,FTW_DEPTH|FTW_PHYS);
}
#endif

// All workers use the current compiler, separate working directories and
// separate files. Drain in declaration order, independent of finish order.
enum { MAX_MEMBERS = 64, MAX_JOBS = 32 };
static int batch_size;
static int job_file(char *path, int index, const char *type) {
    char name[32];
    snprintf(name,sizeof name,"%d.%s", index, type);
    return join(path,workspace,name);
}

static void batch_cleanup(void) {
    for (int i=0;i<batch_size;i++) {
        if (job_file(result,i,"out")) erase(result,0);
        if (job_file(result,i,"err")) erase(result,0);
        if (job_file(result,i,"summary")) erase(result,0);
    }
}

static int replay(int index,const char *type,FILE *stream) {
    if (index<0 || index>=batch_size || !job_file(result,index,type)) return 0;
    FILE *in=input(result);
    if (!in) return 0;
    char buf[16384];
    size_t n;
    int ok=1;
    while ((n=fread(buf,1,sizeof buf,in))!=0)
        if (fwrite(buf,1,n,stream)!=n) { ok=0; break; }
    if (ferror(in) || fflush(stream)) ok=0;
    fclose(in);
    return ok;
}

static const char *batch(char **v,int64_t n) {
    if (!workspace[0] || batch_size || n<7) return "";
    int limit=atoi(v[0]), count=atoi(v[1]);
    if (limit<1 || limit>MAX_JOBS || count<1 || count>MAX_MEMBERS || n<6+count) return "";
    batch_size=count;
    Process active[MAX_MEMBERS]={0};
    char code[MAX_MEMBERS+1]={0};
    static char out[CAP],err[CAP],summary[CAP];
    char **args=calloc(n+3,sizeof *args);
    if (!args) return "";
    args[0]=self; args[1]=v[2]; args[2]="_work"; args[3]=summary;
    // Remaining arguments contain cache settings followed by the member command.
    for (int i=3+count;i<n;i++) args[4+i-3-count]=v[i];
    int next=0, running=0;
    while ((!cancelled && next<count) || running) {
        while (!cancelled && next<count && running<limit) {
            int i=next++;
            if (job_file(out,i,"out") && job_file(err,i,"err") && job_file(summary,i,"summary"))
                active[i]=launch_in(args,out,err,v[3+i]);
            if (active[i]) running++;
            else code[i]='1';
        }
        for (int i=0;i<next;i++) if (active[i]) {
            if (cancelled) {
#ifdef _WIN32
                terminate(active[i]);
#else
                kill(active[i],SIGTERM);
#endif
            }
            int rc=poll_child(active[i]);
            if (rc>=0) {
                code[i]=rc==0?'0':rc==2?'2':'1';
                active[i]=0;
                running--;
            }
        }
        if (running && (next==count || running==limit || cancelled)) pause_ms(1);
    }
    free(args);
    if (cancelled) return "";
    memcpy(result,code,count+1);
    return result;
}

static int jobs(void) {
#ifdef _WIN32
    SYSTEM_INFO info;
    GetSystemInfo(&info);
    long cores=(long)info.dwNumberOfProcessors;
#else
    long cores=sysconf(_SC_NPROCESSORS_ONLN);
#endif
    return cores<1 ? 1 : cores>4 ? 4 : (int)cores;
}

// Executable artifacts live outside the checkout, in a user-private
// directory. A missing or unsuitable cache is a normal uncached build.
static const char *cache_root(void) {
    static char parent[CAP];
#ifdef _WIN32
    const wchar_t *w=_wgetenv(L"GORA_CACHE_DIR");
    if (w && *w) {
        if (!utf8(result,w)) return "";
    } else {
        w=_wgetenv(L"LOCALAPPDATA");
        if (!w || !*w) w=_wgetenv(L"HOME");
        if (!w || !utf8(parent,w) || !join(result,parent,"gorac-work-v1")) return "";
    }
    if (strlen(result)<3 || result[1]!=':' || (result[2]!='/' && result[2]!='\\')) return "";
    for (char *p=result;*p;p++) if (*p=='\\') *p='/';
    if (!directory(result,0)) return "";
#else
    const char *env=getenv("GORA_CACHE_DIR");
    if (env && *env) {
        if (*env!='/' || strlen(env)>=CAP) return "";
        strcpy(result,env);
    } else {
        const char *home=getenv("HOME");
        if (!home || *home!='/' || !join(parent,home,".cache") ||
            !directory(parent,0) || !join(result,parent,"gorac-work-v1")) return "";
    }
    struct stat st;
    if ((mkdir(result,0700) && errno!=EEXIST) || lstat(result,&st) ||
        !S_ISDIR(st.st_mode) || st.st_uid!=geteuid() || (st.st_mode&0077) || access(result,W_OK|X_OK)) return "";
#ifdef ST_NOEXEC
    struct statvfs mount;
    if (statvfs(result,&mount) || (mount.f_flag&ST_NOEXEC)) return "";
#endif
#endif
    return result;
}

// Share the runtime's SHA-256 compression routine. Binary files need
// streaming reads because driver strings are UTF-8 and bounded.
typedef unsigned char Byte;
#define GORA_BLOCK_ONLY
#include "../internal/llvm/runtime/digest.c"
#undef GORA_BLOCK_ONLY
static const char *file_digest(const char *path,int executable) {
    uint64_t id[2];
    if (identity(path,id)!=1) return "";
#ifndef _WIN32
    if (executable && access(path,X_OK)) return "";
#else
    (void)executable;
#endif
    FILE *f=input(path);
    if (!f) return "";
    Word32 state[]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    Byte buf[16384];
    uint64_t length=0;
    size_t n;
    do {
        n=fread(buf,1,sizeof buf,f);
        length+=n;
        for (size_t i=0;i+64<=n;i+=64) sha256_block(state,buf+i);
    } while (n==sizeof buf);
    int ok=feof(f) && !ferror(f);
    fclose(f);
    if (!ok) return "";
    Byte tail[128]={0};
    memcpy(tail,buf+n-n%64,n%64);
    tail[n%64]=128;
    int size=n%64<56?64:128;
    for (int i=0;i<8;i++) tail[size-1-i]=(Byte)((length*8)>>(i*8));
    sha256_block(state,tail);
    if (size==128) sha256_block(state,tail+64);
    for (int i=0;i<8;i++) snprintf(result+8*i,9,"%08x",state[i]);
    return result;
}

// Include the linker search environment and resolved compiler identity.
// An unavailable compiler never counts as a hit.
static const char *link_identity(const char *clang) {
    static char path[CAP];
    if (!*clang) return "";
#ifdef _WIN32
    wchar_t *w=wide(clang);
    static wchar_t full[32768];
    DWORD size=w?SearchPathW(NULL,w,L".exe",32768,full,NULL):0;
    free(w);
    if (!size || size>=32768 || !utf8(path,full)) return "";
    WIN32_FILE_ATTRIBUTE_DATA st;
    if (!GetFileAttributesExW(full,GetFileExInfoStandard,&st)) return "";
    int pos=snprintf(result,CAP,"%s:%lu:%lu:%lu",path,st.ftLastWriteTime.dwHighDateTime,
                     st.ftLastWriteTime.dwLowDateTime,st.nFileSizeLow);
#else
    const char *env=getenv("PATH");
    if (strchr(clang,'/')) {
        if (!realpath(clang,path)) return "";
    } else {
        if (!env || !*env || *env==':' || env[strlen(env)-1]==':' || strstr(env,"::")) return "";
        char *paths=strdup(env), *save=NULL;
        if (!paths) return "";
        int found=0;
        for (char *dir=strtok_r(paths,":",&save);dir;dir=strtok_r(NULL,":",&save))
            if (join(result,dir,clang) && !access(result,X_OK) && realpath(result,path)) { found=1; break; }
        free(paths);
        if (!found) return "";
    }
    struct stat st;
    if (stat(path,&st) || !S_ISREG(st.st_mode) || access(path,X_OK)) return "";
#ifdef __APPLE__
    struct timespec changed=st.st_ctimespec;
#else
    struct timespec changed=st.st_ctim;
#endif
    int pos=snprintf(result,CAP,"%s:%llu:%llu:%lld:%ld",path,(unsigned long long)st.st_ino,
                     (unsigned long long)st.st_size,(long long)changed.tv_sec,changed.tv_nsec);
#endif
    static const char *keys[]={"PATH","LIB","LIBPATH","INCLUDE","SDKROOT","MACOSX_DEPLOYMENT_TARGET",
                                "LIBRARY_PATH","COMPILER_PATH","LDFLAGS","CLANG","DEVELOPER_DIR",NULL};
    for (int i=0;keys[i];i++) {
        if (pos<0 || pos>=CAP) return "";
#ifdef _WIN32
        wchar_t *key=wide(keys[i]);
        const wchar_t *value=key?_wgetenv(key):NULL;
        free(key);
        if (value && !utf8(path,value)) return "";
        const char *val=value?path:NULL;
#else
        const char *val=getenv(keys[i]);
#endif
        pos+=snprintf(result+pos,CAP-pos,"\n%zu:%s",val?strlen(val):0,val?val:"");
    }
    return pos>=0 && pos<CAP ? result : "";
}

// Case processes remain isolated. Fold only complete validated traces,
// so a timeout or an interrupted write cannot grant partial coverage.
static char *hits;
static size_t hit_count;
static const char *begin_hits(const char *size) {
    char *end;
    long n=strtol(size,&end,10);
    if (*end || n<1 || n>(16<<20)) return "";
    free(hits);
    hits=malloc((size_t)n+1);
    if (!hits) return "";
    hit_count=(size_t)n;
    memset(hits,'0',hit_count);
    hits[hit_count]=0;
    return "ok";
}
static const char *take_hits(void) {
    if (!hits || !workspace[0] || !join(result,workspace,"trace")) return "";
    uint64_t id[2];
    if (identity(result,id)!=1) return "";
    FILE *f=input(result);
    if (!f) return "";
    char *bytes=malloc(hit_count);
    int ok=bytes && fread(bytes,1,hit_count,f)==hit_count && fgetc(f)==EOF && !ferror(f) && bytes[0]=='0';
    fclose(f);
    for (size_t i=0;ok && i<hit_count;i++) ok=bytes[i]=='0' || bytes[i]=='1';
    if (ok) for (size_t i=1;i<hit_count;i++) hits[i]|=bytes[i];
    free(bytes);
    return ok?"ok":"";
}

// Copy the cached binary into this process's private scratch directory.
// Hash that exact copy before execution, even if a concurrent run publishes.
static int restore_binary(const char *from) {
#ifdef _WIN32
    if (!join(result,workspace,"0.exe")) return 0;
    wchar_t *a=wide(from), *b=wide(result);
    int ok=a && b && CopyFileW(a,b,FALSE);
    free(a); free(b);
    return ok;
#else
    if (!join(result,workspace,"0")) return 0;
    FILE *in=input(from);
    if (!in) return 0;
    erase(result,0);
    int fd=open(result,O_CREAT|O_EXCL|O_WRONLY,0700);
    if (fd<0) { fclose(in); return 0; }
    char bytes[16384];
    size_t n;
    int ok=1;
    while ((n=fread(bytes,1,sizeof bytes,in))!=0) {
        size_t pos=0;
        while (pos<n) {
            ssize_t len=write(fd,bytes+pos,n-pos);
            if (len<0 && errno==EINTR) continue;
            if (len<=0) { ok=0; break; }
            pos+=len;
        }
        if (!ok) break;
    }
    if (ferror(in) || !feof(in)) ok=0;
    fclose(in);
    if (close(fd)) ok=0;
    if (!ok) erase(result,0);
    return ok;
#endif
}

static void cleanup(void) {
    free(hits);
    batch_cleanup();
    stop(0); stop(1);
    if (!workspace[0]) return;
    static const char *files[] = {"a.ll","b.ll","current.ll","last.err","emit.err","ready","trace",
                                  "0","1","0.exe","1.exe","0.lib","1.lib","0.exp","1.exp",NULL};
    for (int i = 0; files[i]; ++i)
        if (join(result, workspace, files[i])) erase(result, 0);
    if (join(result,workspace,"repo")) discard_repo(result);
    erase(workspace, 1);
}
static int equal_files(const char *left, const char *right) {
    FILE *a = input(left), *b = input(right);
    int same = a && b;
    while (same) {
        char x[8192], y[8192];
        size_t n = fread(x, 1, sizeof x, a);
        if (fread(y, 1, sizeof y, b) != n || memcmp(x,y,n)) same = 0;
        if (n < sizeof x) {
            if (ferror(a) || ferror(b)) same = 0;
            break;
        }
    }
    if (a) fclose(a);
    if (b) fclose(b);
    return same;
}

static const char *inspect(const char *path) {
    FILE *f = input(path);
    if (!f) return "";
    char buf[256];
    const char *kind = "cli";
    while (fgets(buf, sizeof buf, f)) {
        if (!strcmp(buf, "declare ptr @gorac_host(ptr, ptr, i64)\n")) kind = "compiler";
        int port;
        if (sscanf(buf, "call void @serve_dev(i64 %d)", &port) == 1 ||
            sscanf(buf, "call void @serve(i64 %d)", &port) == 1) {
            kind = number(port);
            break;
        }
    }
    fclose(f);
    return kind;
}

// Returned text is borrowed until the next call. The LLVM bridge copies it.
const char *gorac_host(const char *op, char **v, int64_t n) {
    static int started;
    if (!started) { init(); atexit(cleanup); started = 1; }
#define IS(name) (!strcmp(op,name))
    if (IS("stdin-ready")) {
#ifdef _WIN32
        HANDLE h = GetStdHandle(STD_INPUT_HANDLE);
        DWORD available = 0;
        if (GetFileType(h) == FILE_TYPE_DISK) return "yes";
        return PeekNamedPipe(h, NULL, 0, NULL, &available, NULL) && available ? "yes" : "";
#else
        struct pollfd fd = { STDIN_FILENO, POLLIN, 0 };
        return poll(&fd, 1, 0) > 0 && (fd.revents & POLLIN) ? "yes" : "";
#endif
    }
    if (IS("self")) return self;
    if (IS("cwd")) {
#ifdef _WIN32
        static wchar_t dir[32768];
        DWORD n = GetCurrentDirectoryW(32768,dir);
        return n && n<32768 && utf8(result,dir) ? result : "";
#else
        return getcwd(result,sizeof result) ? result : "";
#endif
    }
    if (IS("rollback-lock") && n == 1 && join(result, v[0], "gora.lock")) {
        uint64_t id[2];
        if (identity(result, id) == 1) erase(result, 0);
        return "";
    }
    if (IS("mkdir") && n==1) return directory(v[0],0) ? "ok" : "";
    if (IS("newdir") && n==1) return directory(v[0],1) ? "ok" : "";
    if (IS("exists") && n==1) {
        uint64_t id[2];
        return identity(v[0],id) ? "yes" : "";
    }
    if (IS("git")) {
#ifdef _WIN32
        static wchar_t path[32768], git[32768];
        DWORD len=GetEnvironmentVariableW(L"PATH",path,32768);
        if (len && len<32768) {
            DWORD size=SearchPathW(path,L"git.exe",NULL,32768,git,NULL);
            if (size && size<32768 && utf8(result,git)) return result;
        }
        return "";
#else
        return "git";
#endif
    }
    if (IS("platform")) return PLATFORM;
    if (IS("arch")) return CPU;
    if (IS("version")) return "gorac " GORA_VERSION " (" GORA_REVISION ", LLVM, " PLATFORM "/" CPU ")";
    if (IS("clang")) {
#ifdef _WIN32
        const wchar_t *w = _wgetenv(L"CLANG");
        if (w && *w) return utf8(result, w) ? result : "";
        static wchar_t clang[32768];
        _wsearchenv_s(L"clang.exe", L"PATH", clang, 32768);
        return *clang && utf8(result, clang) ? result : "";
#else
        const char *s = getenv("CLANG");
        return s && *s ? s : "clang";
#endif
    }
    if (IS("protect") && n > 0) {
        uint64_t a[2], b[2];
        int kind = identity(v[0], a);
        if (kind < 0) return "invalid output path";
        if (!kind) return "";
        for (int64_t i = 1; i < n; ++i)
            if (identity(v[i], b) == 1 && a[0] == b[0] && a[1] == b[1]) return "output would overwrite input";
        return "";
    }
    if (IS("temp") && n == 1 && !workspace[0]) {
        const char *base = ".";
        char *sep = last_separator(v[0]);
        if (sep) { sep[1] = 0; base = v[0]; }
        else if (!*v[0]) {
#ifdef _WIN32
            static wchar_t tmp[32768];
            DWORD size = GetTempPathW(32768, tmp);
            if (size && size < 32768 && utf8(result, tmp)) base = result;
#else
            const char *tmp = getenv("TMPDIR");
            base = tmp && *tmp ? tmp : "/tmp";
#endif
        }
        return new_dir(base) ? workspace : "";
    }
    // A workspace child runs this exact compiler. Never change the
    // parent's working directory or look up a binary inside the member.
    if (IS("restore-bin") && n==1 && workspace[0]) {
        uint64_t id[2];
        return identity(v[0],id)==1 && restore_binary(v[0])?"ok":"";
    }
    if (IS("jobs")) return number(jobs());
    if (IS("batch")) return batch(v,n);
    if (IS("report") && !n) { reporting=1; return "ok"; }
    if (IS("replay") && n==1) {
        int index=atoi(v[0]);
        fflush(stdout); fflush(stderr);
        return replay(index,"out",reporting?stderr:stdout) && replay(index,"err",stderr)?"ok":"";
    }
    if (IS("cache")) return cache_root();
    if (IS("digest") && n==1) return file_digest(v[0],0);
    if (IS("executable") && n==1) return file_digest(v[0],1);
    if (IS("link-id") && n==1) return link_identity(v[0]);
    if (IS("begin-hits") && n==1) return begin_hits(v[0]);
    if (IS("take-hits")) return take_hits();
    if (IS("hits")) return hits?hits:"";
    if (IS("member") && n >= 3 && !strcmp(v[1], self))
        return number(wait_child(launch_in(v+1, NULL, NULL, v[0])));
    if (IS("test") && (n == 3 || n == 4)) {
        // Keep timeout distinct from all case exit codes, including 124.
        char *end = NULL;
        long ms = strtol(v[0], &end, 10);
        if (!*v[0] || *end || ms < 0 || ms > 86400000) return "invalid";
        if (n==4) {
            uint64_t id[2];
            if (!workspace[0] || !join(result,workspace,"trace") || strcmp(v[3],result)) return "invalid";
            erase(result,0);
            if (identity(result,id)) return "invalid";
        }
        uint64_t deadline = ms ? milliseconds() + ms : 0;
        int code = wait_until(launch(v + 1, NULL, NULL), deadline);
        return code < 0 ? "timeout" : number(code);
    }
    if (IS("exec") && n) {
        // run executes the linked temporary program. Inspect only this
        // program's IR, never user-supplied arguments or the Clang command.
        const char *binary = !strcmp(PLATFORM, "windows") ? "0.exe" : "0";
        if (workspace[0] && join(result, workspace, binary) && !strcmp(v[0], result)
            && join(result, workspace, "a.ll")) {
            const char *kind = inspect(result);
            if (*kind >= '0' && *kind <= '9') return number(run_server(v));
        }
        return number(wait_child(launch(v, NULL, NULL)));
    }
    if (IS("emit") && n > 2) return number(wait_child(launch(v+2, v[0], v[1])));
    if (IS("kind") && n == 1) return inspect(v[0]);
    if (IS("move") && n == 2) return move_file(v[0], v[1]) ? "ok" : "";
    if (IS("equal") && n == 2) return equal_files(v[0], v[1]) ? "yes" : "";
    if (IS("cancelled")) return cancelled ? "yes" : "";
    if (IS("wait")) {
        pause_ms(250);
        if (input_closed()) cancelled = 1;
        return cancelled ? "stop" : "";
    }
    if (n && (IS("start") || IS("alive") || IS("stop"))) {
        int slot = !strcmp(v[0], "1");
        if (IS("stop")) { stop(slot); return ""; }
        if (IS("start") && n == 3 && !servers[slot]) {
            if (!workspace[0] || !join(result, workspace, "ready") || strcmp(result, v[2])) return "";
            erase(v[2], 0);
            launch_server(slot, v+1);
        }
        for (int i = 0; servers[slot] && !cancelled; ++i) {
            if (poll_child(servers[slot]) >= 0) { forget(slot); break; }
            if (IS("alive")) return "yes";
            uint64_t id[2];
            if (n == 3 && identity(v[2], id) == 1) return "yes";
            if (i >= 500) break;
            pause_ms(10);
        }
        stop(slot);
    }
    return "";
}

// A failed analysis unwinds only its own CLI heap. Keep jmp_buf and the
// platform calling convention on the host side of the LLVM boundary.
static _Thread_local jmp_buf analysis;
static void escape_analysis(void) { longjmp(analysis,1); }
void gorac_guard(void (*invoke)(void *),void *input,void (**escape)(void)) {
    *escape=escape_analysis;
    if (!setjmp(analysis)) invoke(input);
    *escape=NULL;
}
