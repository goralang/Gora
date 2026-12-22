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
static int info(void *h,U *id) {
    D data[13];
    if (!GetFileInformationByHandle(h,data)) return 0;
    if (id) {
        id[0]=data[7];
        id[1]=((U)data[11]<<32)|data[12];
    }
    return data[0]&16 ? 2 : 1;
}
int os_kind(char *s,U *id,int follow) {
    W *w=wide(s);
    if (!w) return 0;
    D attr=GetFileAttributesW(w);
    int kind=0;
    if (attr!=0xffffffff && (follow || !(attr&1024))) {
        void *h=CreateFileW(w,0,7,0,3,0x02000000,0);
        if (h!=INVALID) { kind=info(h,id); CloseHandle(h); }
    }
    free(w);
    return kind;
}
void *os_open(char *s) {
    W *w=wide(s);
    if (!w) return 0;
    void *h=CreateFileW(w,0x80000000,7,0,3,128,0);
    free(w);
    if (h==INVALID) return 0;
    if (info(h,0)!=1) { CloseHandle(h); return 0; }
    return h;
}
int os_read(void *h,Byte *buf,int n) {
    D done;
    return ReadFile(h,buf,n,&done,0) ? (int)done : -1;
}
void os_close(void *h) { CloseHandle(h); }
int os_write(int fd,const void *buf,int n) { return _write(fd,buf,n); }
int os_replace(char *s,const Byte *buf,int n) {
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
                else { DeleteFileW(tmp); status=3; }
            }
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
int os_kind(char *s,U *id,int follow) {
    int mode=metadata(s,-1,id,follow)&0170000;
    return mode==0100000 ? 1 : mode==0040000 ? 2 : 0;
}
void *os_open(char *s) {
    void *f=fopen(s,"rb");
    if (f && (metadata(0,fileno(f),0,1)&0170000)!=0100000) { fclose(f); return 0; }
    return f;
}
int os_read(void *h,Byte *buf,int n) {
    int done=fread(buf,1,n,h);
    return ferror(h) ? -1 : done;
}
void os_close(void *h) { fclose(h); }
int os_write(int fd,const void *buf,int n) { return (int)write(fd,buf,n); }
int os_replace(char *s,const Byte *buf,int n) {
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
        if (close(fd) || bad || done!=n || rename(tmp,s)) { unlink(tmp); status=3; }
        else status=0;
    }
    free(tmp);
    return status;
}
#endif
