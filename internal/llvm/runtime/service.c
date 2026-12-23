// Time, math and random primitives share the checked value ABI. Only
// calendar conversion and math are available to the static interpreter.
extern I os_unix_ms(void);
extern int os_sleep_ms(int);
extern int os_entropy(Byte *,int);

API V time_unix_ms(void) {
    I t=os_unix_ms();
    return t==-1 ? error("clock unavailable") : ok(integer(t));
}
API V time_monotonic_ms(void) {
    I t=os_time();
    return t<0 ? error("clock unavailable") : ok(integer(t));
}
API V time_sleep_ms(V duration) {
    I ms=number(duration);
    if (ms<0 || ms>60000) return error("invalid sleep duration");
    return os_sleep_ms((int)ms) ? ok((V){0}) : error("sleep failed");
}

// Gregorian dates, years 0001 through 9999. Days since 0001-01-01
// stay nonnegative, so timestamps before 1970 need no rounding special case.
enum { UNIX_DAY=719162, DAY_MS=86400000 };
static I year_start(int year) {
    I y=year-1;
    return y*365+y/4-y/100+y/400;
}
static int month_size(int y,int m) {
    static const int days[]={31,28,31,30,31,30,31,31,30,31,30,31};
    return days[m-1]+(m==2 && y%4==0 && (y%100!=0 || y%400==0));
}
static int read_digits(Byte *p,int n) {
    int x=0;
    for (int i=0;i<n;++i) {
        if (!decimal_digit(p[i])) return -1;
        x=x*10+p[i]-'0';
    }
    return x;
}
static I parse_timestamp(Node *s) {
    Byte *p=s->bytes;
    if (s->len!=24 || p[4]!='-' || p[7]!='-' || p[10]!='T' || p[13]!=':' ||
        p[16]!=':' || p[19]!='.' || p[23]!='Z') return -1;
    int y=read_digits(p,4),m=read_digits(p+5,2),d=read_digits(p+8,2);
    int h=read_digits(p+11,2),min=read_digits(p+14,2),sec=read_digits(p+17,2);
    int ms=read_digits(p+20,3);
    if (y<1 || m<1 || m>12 || d<1 || d>month_size(y,m) ||
        h<0 || h>23 || min<0 || min>59 || sec<0 || sec>59 || ms<0) return -1;
    I days=year_start(y)+d-1;
    for (int i=1;i<m;++i) days+=month_size(y,i);
    return days*DAY_MS+((h*60+min)*60+sec)*1000+ms;
}
API V time_parse_utc(V raw) {
    I t=parse_timestamp(text(raw));
    drop(raw);
    return t<0 ? error("invalid UTC timestamp") : ok(integer(t-(I)UNIX_DAY*DAY_MS));
}
static void put_digits(char *p,int x,int n) {
    while (n) { p[--n]='0'+x%10; x/=10; }
}
API V time_format_utc(V value) {
    I t=number(value);
    if (t<-(I)UNIX_DAY*DAY_MS || t>=(year_start(10000)-UNIX_DAY)*DAY_MS)
        return error("timestamp out of range");
    t+=(I)UNIX_DAY*DAY_MS;
    I days=t/DAY_MS;
    int y=1,hi=10000;
    while (hi-y>1) {
        int mid=(hi+y)/2;
        if (year_start(mid)<=days) y=mid;
        else hi=mid;
    }
    days-=year_start(y);
    int m=1;
    while (days>=month_size(y,m)) { days-=month_size(y,m); ++m; }
    char buf[]="0000-00-00T00:00:00.000Z";
    put_digits(buf,y,4);
    put_digits(buf+5,m,2);
    put_digits(buf+8,(int)days+1,2);
    put_digits(buf+11,t/3600000%24,2);
    put_digits(buf+14,t/60000%60,2);
    put_digits(buf+17,t/1000%60,2);
    put_digits(buf+20,t%1000,3);
    return ok(literal(buf,24));
}

API V math_abs(V x) {
    if (x.tag==FLOAT) return ok((V){FLOAT,(I)((U)x.bits&~SIGN64)});
    I n=number(x);
    if ((U)n==SIGN64) return error("integer overflow");
    return ok(integer(n<0 ? -n : n));
}
static int math_less(V a,V b) {
    if (a.tag==INT) return number(a)<number(b);
    double x=real(a),y=real(b);
    // Prefer -0 in min and +0 in max, independently of argument order.
    return x<y || (x==y && a.bits<b.bits);
}
API V math_min(V a,V b) {
    if (a.tag!=b.tag) { drop(a); drop(b); return error("different numeric types"); }
    return ok(math_less(a,b) ? a : b);
}
API V math_max(V a,V b) {
    if (a.tag!=b.tag) { drop(a); drop(b); return error("different numeric types"); }
    return ok(math_less(a,b) ? b : a);
}
API V math_clamp(V x,V low,V high) {
    if (x.tag!=low.tag || x.tag!=high.tag) {
        drop(x); drop(low); drop(high);
        return error("different numeric types");
    }
    // The sign of zero breaks ties in min/max, not in range validation.
    if (x.tag==FLOAT) {
        double v=real(x),lo=real(low),hi=real(high);
        if (hi<lo) return error("invalid clamp range");
        return ok(v<lo ? low : v>hi ? high : x);
    }
    if (math_less(high,low)) return error("invalid clamp range");
    return ok(math_less(x,low) ? low : math_less(high,x) ? high : x);
}
API V math_sqrt(V v) {
    double x=real(v);
    if (x<0) return error("negative square root");
    return ok(floating(__builtin_sqrt(x)));
}
// Round halfway away from zero. Integers at and above 2^52 already
// occupy all available precision. Keep signed zero after truncation.
static V rounded_value(V v,int direction) {
    double x=real(v);
    if (x>=0x1p52 || x<=-0x1p52) return ok(v);
    I i=(I)x;
    double fraction=x-(double)i;
    if (direction<0 && fraction<0) --i;
    if (direction>0 && fraction>0) ++i;
    if (!direction && (fraction>=0.5 || fraction<=-0.5)) i+=x<0 ? -1 : 1;
    return ok(!i && v.bits<0 ? (V){FLOAT,(I)SIGN64} : floating((double)i));
}
API V math_floor(V v) { return rounded_value(v,-1); }
API V math_ceil(V v) { return rounded_value(v,1); }
API V math_round(V v) { return rounded_value(v,0); }
API V math_powi(V x,V exponent) {
    require_tag(x,FLOAT);
    I n=number(exponent);
    U count=n<0 ? 0-(U)n : (U)n;
    V out=floating(1.0);
    const char *why=0;
    if (n<0) why=calculate(out,x,FDIV,&x);
    while (count && !why) {
        if (count&1) why=calculate(out,x,FMUL,&out);
        count>>=1;
        if (count && !why) why=calculate(x,x,FMUL,&x);
    }
    return why ? error(why) : ok(out);
}

// Charge actual draws, including rejected samples, to the shared request.
enum { RANDOM_LIMIT=4096 };
static const char *draw(Byte *out,int n) {
    if (current) {
        if (n>RANDOM_LIMIT-current->random_bytes) return "random budget exceeded";
        current->random_bytes+=n;
    }
    return os_entropy(out,n) ? 0 : "random source unavailable";
}
API V random_below(V bound) {
    I n=number(bound);
    if (n<=0) return error("invalid random bound");
    U mod=(U)n,threshold=(0-mod)%mod;
    for (int i=0;i<64;++i) {
        U x;
        const char *why=draw((Byte *)&x,8);
        if (why) return error(why);
        if (x>=threshold) return ok(integer(x%mod));
    }
    return error("random retry limit");
}
API V random_unit(void) {
    U x;
    const char *why=draw((Byte *)&x,8);
    return why ? error(why) : ok(floating((double)(x>>11)*0x1p-53));
}
static V random_data(V count,int hex) {
    I n=number(count);
    if (n<1 || n>RANDOM_LIMIT) return error("invalid random length");
    Byte raw[RANDOM_LIMIT];
    const char *why=draw(raw,(int)n);
    if (why) return error(why);
    V result=fresh(hex ? STRING : BYTES);
    spend(hex ? 2*n : n);
    if (!hex) add(node(result),raw,n);
    else {
        const char *digits="0123456789abcdef";
        for (int i=0;i<n;++i) {
            byte(node(result),digits[raw[i]>>4]);
            byte(node(result),digits[raw[i]&15]);
        }
    }
    return ok(result);
}
API V random_bytes(V count) { return random_data(count,0); }
API V random_hex(V count) { return random_data(count,1); }
