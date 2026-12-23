// Wall time and elapsed time deliberately use separate OS clocks.
#ifdef WINDOWS
extern void GetSystemTimeAsFileTime(U *);
extern int BCryptGenRandom(void *,Byte *,D,D);
I os_unix_ms(void) {
    U value;
    GetSystemTimeAsFileTime(&value);
    return (I)(value/10000)-11644473600000LL;
}
int os_sleep_ms(int ms) { Sleep(ms); return 1; }
int os_entropy(Byte *out,int n) { return BCryptGenRandom(0,out,n,2)==0; }
#else
extern int nanosleep(const I *,I *);
I os_unix_ms(void) {
    I ts[2];
    if (clock_gettime(0,ts)) return -1;
    return ts[0]*1000+ts[1]/1000000;
}
int os_sleep_ms(int ms) {
    I t[2]={ms/1000,(ms%1000)*1000000};
    while (nanosleep(t,t)) if (!interrupted()) return 0;
    return 1;
}
#ifdef DARWIN
extern int getentropy(void *,U);
int os_entropy(Byte *out,int n) {
    while (n) {
        int step=n>256 ? 256 : n;
        if (getentropy(out,step)) return 0;
        n-=step;
        out+=step;
    }
    return 1;
}
#else
extern I getrandom(void *,U,unsigned);
int os_entropy(Byte *out,int n) {
    while (n) {
        I count=getrandom(out,n,0);
        if (count<0 && interrupted()) continue;
        if (count<=0) return 0;
        out+=count;
        n-=(int)count;
    }
    return 1;
}
#endif
#endif
