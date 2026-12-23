// 64-bit system ABIs. No platform structs or wide strings cross into values.ll.
// All returned UTF-8 buffers belong to the caller. kind: 1 file, 2 directory.
typedef unsigned long long U;
typedef long long I;
typedef unsigned char Byte;
extern void *malloc(U);
extern void free(void *);
extern void *memcpy(void *, const void *, U);
extern void fail(void);
extern int gora_main(void);
static int count;
#ifndef WINDOWS
static U size_of(const char *s) { U n=0; while (s[n]) ++n; return n; }
static char *copy_name(const char *s) {
    U n=size_of(s)+1;
    char *p=malloc(n);
    if (!p) fail();
    return memcpy(p,s,n);
}

#endif
#ifdef WINDOWS
typedef unsigned short W;
typedef unsigned D;
#define INVALID ((void *)-1)
extern int MultiByteToWideChar(D,D,const char *,int,W *,int);
extern int WideCharToMultiByte(D,D,const W *,int,char *,int,void *,void *);
extern D GetFileAttributesW(const W *);
extern void *CreateFileW(const W *,D,D,void *,D,D,void *);
extern int GetFileInformationByHandle(void *,D *);
extern int CloseHandle(void *);
extern int ReadFile(void *,void *,D,D *,void *);
extern int WriteFile(void *,const void *,D,D *,void *);
extern int DeleteFileW(const W *);
extern int MoveFileExW(const W *,const W *,D);
extern void *FindFirstFileW(const W *,void *);
extern int FindNextFileW(void *,void *);
extern int FindClose(void *);
extern D GetLastError(void);
extern void SetLastError(D);
extern D GetEnvironmentVariableW(const W *,W *,D);
extern D GetCurrentDirectoryW(D,W *);
extern int GetFileSizeEx(void *,I *);
extern D GetCurrentProcessId(void);
extern int _setmode(int,int);
extern int _write(int,const void *,D);
extern int _read(int,void *,D);
int os_stdin(Byte *p,int size) { return _read(0,p,size); }
static W **arguments;
int wmain(int argc,W **argv) {
    count=argc; arguments=argv;
    _setmode(0,32768); _setmode(1,32768); _setmode(2,32768);
    return gora_main();
}
static W *wide(const char *s) {
    int n=MultiByteToWideChar(65001,8,s,-1,0,0);
    if (!n) return 0;
    W *w=malloc(2*n+64);
    if (!w) fail();
    if (!MultiByteToWideChar(65001,8,s,-1,w,n)) { free(w); return 0; }
    return w;
}
static char *utf8(const W *s) {
    int n=WideCharToMultiByte(65001,128,s,-1,0,0,0,0);
    if (!n) return 0;
    char *p=malloc(n);
    if (!p) fail();
    if (!WideCharToMultiByte(65001,128,s,-1,p,n,0,0)) { free(p); return 0; }
    return p;
}
char *os_arg(int i) { return i<count ? utf8(arguments[i]) : 0; }
int os_windows(void) { return 1; }
static const char *file_error(D code) {
    if (code==2 || code==3) return "file not found";
    if (code==5 || code==19 || code==32 || code==65) return "permission denied";
    if (code==206) return "path too long";
    if (code==123 || code==161) return "invalid path";
    if (code==267) return "not a directory";
    return "file operation failed";
}
const char *os_env(char *name,int limit,char **value) {
    W *key=wide(name);
    if (!key) return "invalid environment name";
    W *buf=malloc(2*(limit+1));
    if (!buf) fail();
    SetLastError(0);
    D n=GetEnvironmentVariableW(key,buf,limit+1);
    D code=GetLastError();
    free(key);
    const char *why=0;
    if (!n && code) {
        if (code!=203) why="cannot read environment";
    } else if (n>(D)limit) why="environment value too large";
    else {
        buf[n]=0;
        *value=utf8(buf);
        if (!*value) why="invalid UTF-8";
    }
    free(buf);
    return why;
}
const char *os_cwd(char **out,int max) {
    W *buf=malloc(2*(max+1));
    if (!buf) fail();
    D n=GetCurrentDirectoryW(max+1,buf);
    const char *why=!n ? file_error(GetLastError()) : n>(D)max ? "path too long" : 0;
    if (!why && !(*out=utf8(buf))) why="invalid UTF-8";
    free(buf);
    return why;
}
static int info(void *h,U *id) {
    D data[13];
    if (!GetFileInformationByHandle(h,data)) return 0;
    if (id) {
        id[0]=data[7];
        id[1]=((U)data[11]<<32)|data[12];
    }
    return data[0]&16 ? 2 : 1;
}
static int inspect(char *s,U *id,int follow,const char **why) {
    W *w=wide(s);
    if (!w) { *why="invalid path"; return 0; }
    D attr=GetFileAttributesW(w);
    int kind=0;
    if (attr==0xffffffff) *why=file_error(GetLastError());
    else if (follow || !(attr&1024)) {
        void *h=CreateFileW(w,0,7,0,3,0x02000000,0);
        if (h==INVALID) *why=file_error(GetLastError());
        else {
            kind=info(h,id);
            if (!kind) *why=file_error(GetLastError());
            CloseHandle(h);
        }
    }
    free(w);
    return kind;
}
void *os_open(char *s,const char **why) {
    W *w=wide(s);
    if (!w) { *why="invalid path"; return 0; }
    void *h=CreateFileW(w,0x80000000,7,0,3,128,0);
    if (h==INVALID) *why=file_error(GetLastError());
    free(w);
    if (h==INVALID) return 0;
    if (info(h,0)!=1) { *why="expected a regular file"; CloseHandle(h); return 0; }
    return h;
}
I os_size(void *h) {
    I size;
    return GetFileSizeEx(h,&size) ? size : -1;
}
int os_read(void *h,Byte *buf,int n) {
    D done;
    return ReadFile(h,buf,n,&done,0) ? (int)done : -1;
}
void os_close(void *h) { CloseHandle(h); }
int os_write(int fd,const void *buf,int n) { return _write(fd,buf,n); }
static int replace_file(char *s,const Byte *buf,int n,const char **why) {
    W *dest=wide(s), *tmp=wide(s);
    int status=2;
    if (dest && tmp) {
        D attr=GetFileAttributesW(dest);
        if (attr!=0xffffffff && (attr&(16|1024))) status=1;
        else {
            int pos=0;
            while (tmp[pos]) ++pos;
            while (pos && tmp[pos-1]!='/' && tmp[pos-1]!='\\') --pos;
            void *h=INVALID;
            for (int i=0;i<128 && h==INVALID;++i) {
                const char *prefix=".gora-";
                int j=pos;
                while (*prefix) tmp[j++]=*prefix++;
                U v=(U)GetCurrentProcessId()*128+i;
                do { tmp[j++]='0'+v%10; v/=10; } while (v);
                tmp[j]=0;
                int k=0;
                while (tmp[k] && tmp[k]==dest[k]) ++k;
                if (tmp[k] || dest[k]) h=CreateFileW(tmp,0x40000000,0,0,1,128,0);
            }
            if (h!=INVALID) {
                D done=0;
                int ok=!n || (WriteFile(h,buf,n,&done,0) && done==(D)n);
                if (CloseHandle(h) && ok && MoveFileExW(tmp,dest,1)) status=0;
                else { *why=file_error(GetLastError()); DeleteFileW(tmp); status=3; }
            } else *why=file_error(GetLastError());
        }
    }
    free(dest); free(tmp);
    return status;
}
typedef struct { void *h; int first; D data[150]; } Search;
void *os_dir(char *s) {
    W *w=wide(s);
    if (!w) return 0;
    int n=0;
    while (w[n]) ++n;
    if (n && w[n-1]!='/' && w[n-1]!='\\') w[n++]='/';
    w[n++]='*'; w[n]=0;
    Search *p=malloc(sizeof(Search));
    if (!p) fail();
    p->first=1; p->h=FindFirstFileW(w,p->data);
    free(w);
    if (p->h==INVALID) { free(p); return 0; }
    return p;
}
char *os_next(void *dir,int *bad) {
    Search *p=dir;
    if (!p->first && !FindNextFileW(p->h,p->data)) {
        *bad=GetLastError()!=18;
        return 0;
    }
    p->first=0;
    char *name=utf8((W *)(p->data+11));
    if (!name) *bad=1;
    return name;
}
void os_end(void *dir) {
    Search *p=dir;
    FindClose(p->h); free(p);
}
#else
extern int mkstemp(char *);
extern int fchmod(int,int);
extern int close(int);
extern int rename(const char *,const char *);
extern int unlink(const char *);
extern I write(int,const void *,U);
extern I read(int,void *,U);
int os_stdin(Byte *p,int size) { return (int)read(0,p,size); }
extern void *fopen(const char *,const char *);
extern int fileno(void *);
extern int fclose(void *);
extern U fread(void *,U,U,void *);
extern int ferror(void *);

static char **arguments;
int main(int argc,char **argv) {
    count=argc; arguments=argv;
    return gora_main();
}
char *os_arg(int i) { return i<count ? copy_name(arguments[i]) : 0; }
#ifdef DARWIN
// Darwin x86_64 exports suffixed 64-bit inode APIs; arm64 uses the
// unsuffixed names. Resolve the matching directory and stat ABIs together.
extern void *dlsym(void *,const char *);
extern int *__error(void);
static void *symbol(const char *wide,const char *plain) {
    void *p=dlsym((void *)-2,wide);
    return p ? p : dlsym((void *)-2,plain);
}
static int metadata(char *s,int fd,U *id,int follow) {
    U st[32];
    int rc;
    if (fd>=0) {
        int (*f)(int,void *)=symbol("fstat$INODE64","fstat");
        rc=f(fd,st);
    } else {
        int (*f)(char *,void *)=follow ? symbol("stat$INODE64","stat") : symbol("lstat$INODE64","lstat");
        rc=f(s,st);
    }
    if (rc) return 0;
    if (id) { id[0]=(unsigned)st[0]; id[1]=st[1]; }
    return (st[0]>>32)&0177777;
}
void *os_dir(char *s) {
    void *(*open_dir)(char *)=symbol("opendir$INODE64","opendir");
    return open_dir(s);
}
char *os_next(void *dir,int *bad) {
    char *(*next)(void *)=symbol("readdir$INODE64","readdir");
    *__error()=0;
    char *p=next(dir);
    if (!p && *__error()) *bad=1;
    return p ? copy_name(p+21) : 0;
}
#else
// Linux statx and dirent64 have fixed layouts on both supported targets.
extern int statx(int,const char *,int,unsigned,void *);
extern int *__errno_location(void);
extern int closedir(void *);
extern void *opendir(const char *);
extern char *readdir(void *);
static int metadata(char *s,int fd,U *id,int follow) {
    U st[32];
    if (statx(fd>=0 ? fd : -100,fd>=0 ? "" : s,fd>=0 ? 4096 : follow ? 0 : 256,0x7ff,st)) return 0;
    if (id) { id[0]=st[17]; id[1]=st[4]; }
    return (st[3]>>32)&0177777;
}
void *os_dir(char *s) { return opendir(s); }
char *os_next(void *dir,int *bad) {
    *__errno_location()=0;
    char *p=readdir(dir);
    if (!p && *__errno_location()) *bad=1;
    return p ? copy_name(p+19) : 0;
}
#endif
void os_end(void *dir) {
#ifdef DARWIN
    int (*finish)(void *)=symbol("closedir$INODE64","closedir");
    finish(dir);
#else
    closedir(dir);
#endif
}
extern char *getenv(const char *);
extern char *getcwd(char *,U);
extern int fseek(void *,I,int);
extern I ftell(void *);
int os_windows(void) { return 0; }
static const char *file_error(void) {
#ifdef DARWIN
    int code=*__error();
    if (code==63 || code==34) return "path too long";
#else
    int code=*__errno_location();
    if (code==36 || code==34) return "path too long";
#endif
    if (code==2) return "file not found";
    if (code==1 || code==13 || code==30) return "permission denied";
    if (code==20) return "not a directory";
    return "file operation failed";
}
const char *os_env(char *name,int limit,char **value) {
    const char *s=getenv(name);
    if (s) {
        for (int i=0;s[i];++i) if (i>=limit) return "environment value too large";
        *value=copy_name(s);
    }
    return 0;
}
const char *os_cwd(char **out,int max) {
    *out=malloc(max+1);
    if (!*out) fail();
    return getcwd(*out,max+1) ? 0 : file_error();
}
static int inspect(char *s,U *id,int follow,const char **why) {
    int mode=metadata(s,-1,id,follow)&0170000;
    if (!mode) { *why=file_error(); return 0; }
    return mode==0100000 ? 1 : mode==0040000 ? 2 : 3;
}
void *os_open(char *s,const char **why) {
    void *f=fopen(s,"rb");
    if (!f) *why=file_error();
    else if ((metadata(0,fileno(f),0,1)&0170000)!=0100000) {
        *why="expected a regular file";
        fclose(f);
        return 0;
    }
    return f;
}
I os_size(void *h) { return fseek(h,0,2) ? -1 : ftell(h); }
int os_read(void *h,Byte *buf,int n) {
    int done=fread(buf,1,n,h);
    return ferror(h) ? -1 : done;
}
void os_close(void *h) { fclose(h); }
int os_write(int fd,const void *buf,int n) { return (int)write(fd,buf,n); }
static int replace_file(char *s,const Byte *buf,int n,const char **why) {
    int mode=metadata(s,-1,0,0);
    if (mode && (mode&0170000)!=0100000) return 1;
    U len=size_of(s);
    while (len && s[len-1]!='/') --len;
    char *tmp=malloc(len+13);
    if (!tmp) fail();
    memcpy(tmp,s,len);
    memcpy(tmp+len,".gora-XXXXXX",13);
    int fd=mkstemp(tmp);
    int status=2;
    if (fd>=0) {
        int done=0;
        while (done<n) {
            I step=write(fd,buf+done,n-done);
            if (step<=0) break;
            done+=step;
        }
        int bad=mode && fchmod(fd,mode&0777);
        if (close(fd) || bad || done!=n || rename(tmp,s)) {
            *why=file_error();
            unlink(tmp);
            status=3;
        }
        else status=0;
    } else *why=file_error();
    free(tmp);
    return status;
}
#endif

// Preserve the original coarse failure codes of the existing file APIs.
int os_kind(char *s,U *id,int follow) {
    const char *why=0;
    int k=inspect(s,id,follow,&why);
    return k==3 ? 0 : k;
}
int os_inspect(char *s,const char **why) { return inspect(s,0,1,why); }
int os_replace(char *s,const Byte *buf,int n) {
    const char *why=0;
    return replace_file(s,buf,n,&why);
}
const char *os_write_text(char *s,const Byte *buf,int n) {
    const char *why=0;
    int rc=replace_file(s,buf,n,&why);
    if (!rc) return 0;
    if (why) return why;
    return rc==1 ? "expected a regular file" : "cannot write file";
}
