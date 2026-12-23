// Binary64 values are immediate. Parsing and rendering use bounded integer
// arithmetic only, independent of the platform C library and locale.
typedef union { double value; U bits; } Binary64;
static double real(V v) {
    require_tag(v,FLOAT);
    return (Binary64){.bits=(U)v.bits}.value;
}
static V floating(double x) { return (V){FLOAT,(I)(Binary64){.value=x}.bits}; }
#define SIGN64 ((U)1<<63)
#define ONE52 ((U)1<<52)
#define INF64 ((U)2047<<52)

// A halfway boundary is an integer of at most 55 bits times 2^k, k >= -1076.
// Its terminating decimal expansion has < 800 significant digits. After
// that point just remember whether there was a nonzero tail. For exponent
// -324 the largest denominator is 10^1123, plus room for normalization.
enum { BASE10=1000000000, KEEP=800, LIMBS=128 };
typedef struct { unsigned limb[LIMBS]; int n; } Big;
static void scale(Big *a,unsigned factor,unsigned carry) {
    for (int i=0;i<a->n;++i) {
        U x=(U)a->limb[i]*factor+carry;
        a->limb[i]=x%BASE10;
        carry=x/BASE10;
    }
    if (carry) {
        check(a->n<LIMBS);
        a->limb[a->n++]=carry;
    }
}
static int order(const Big *a,const Big *b) {
    if (a->n!=b->n) return a->n-b->n;
    for (int i=a->n-1;i>=0;--i)
        if (a->limb[i]!=b->limb[i]) return (int)a->limb[i]-(int)b->limb[i];
    return 0;
}
static void subtract(Big *a,const Big *b) {
    int borrow=0;
    for (int i=0;i<a->n;++i) {
        int x=(int)a->limb[i]-(i<b->n ? (int)b->limb[i] : 0)-borrow;
        borrow=x<0;
        a->limb[i]=borrow ? x+BASE10 : x;
    }
    while (a->n && !a->limb[a->n-1]) --a->n;
}
static void power10(Big *a,int n) {
    while (n>=9) { scale(a,BASE10,0); n-=9; }
    while (n--) scale(a,10,0);
}

// Compute 53 quotient bits and compare the remainder with exactly half.
// Clamp the exponent first so subnormals undergo only one rounding.
static U rounded(Big *a,int power,int sticky) {
    Big b={{1},1};
    if (power<0) power10(&b,-power);
    else power10(a,power);
    int e=0;
    if (order(a,&b)<0) {
        while (e>-1022 && order(a,&b)<0) {
            int shift=b.n>a->n+1 && e>=-994 ? 28 : 1;
            scale(a,1u<<shift,0);
            e-=shift;
        }
    } else {
        while (order(a,&b)>=0) {
            int shift=a->n>b.n+1 ? 28 : 1;
            scale(&b,1u<<shift,0);
            e+=shift;
        }
        scale(a,2,0);
        --e;
    }
    if (e>1023) return INF64;
    U q=0;
    for (int i=0;i<53;++i) {
        q<<=1;
        if (order(a,&b)>=0) { ++q; subtract(a,&b); }
        scale(a,2,0);
    }
    int cmp=order(a,&b);
    if (cmp>0 || (!cmp && (sticky || (q&1)))) ++q;
    return ((U)(e+1022)<<52)+q;
}
static int decimal_digit(Byte c) { return c>='0' && c<='9'; }
static const char *parse_real(Node *s,V *out) {
    const char *invalid="invalid float";
    const Byte *p=s->bytes;
    I i=0,n=s->len;
    if (!n) return invalid;
    U sign=p[0]=='-' ? SIGN64 : 0;
    if (sign || p[0]=='+') ++i;
    if (i==n || !decimal_digit(p[i])) return invalid;
    if (p[i]=='0' && i+1<n && decimal_digit(p[i+1])) return invalid;
    Big a={0};
    int fraction=0,count=0,sticky=0,power=0;
    for (;i<n;++i) {
        if (!fraction && p[i]=='.') {
            if (i+1==n || !decimal_digit(p[i+1])) return invalid;
            fraction=1;
            continue;
        }
        if (!decimal_digit(p[i])) break;
        int d=p[i]-'0';
        power-=fraction;
        if (!count && !d) continue;
        if (count<KEEP) { scale(&a,10,d); ++count; }
        else { ++power; sticky|=d; }
    }
    if (i<n && (p[i]=='e' || p[i]=='E')) {
        ++i;
        int neg=i<n && p[i]=='-';
        if (neg || (i<n && p[i]=='+')) ++i;
        if (i==n || !decimal_digit(p[i])) return invalid;
        int e=0;
        while (i<n && decimal_digit(p[i])) {
            if (e<=LIMIT+KEEP) e=e*10+(p[i]-'0');
            ++i;
        }
        power+=neg ? -e : e;
    }
    if (i!=n) return invalid;
    U bits=0;
    if (count) {
        if (power+count>309) return "float overflow";
        if (power+count<-323) return "float underflow";
        bits=rounded(&a,power,sticky);
        if (bits>=INF64) return "float overflow";
        if (!bits) return "float underflow";
    }
    *out=(V){FLOAT,(I)(sign|bits)};
    return 0;
}

// Exact decimal digits of m * 2^e and the exponent of the first digit.
typedef struct { int n,exp; Byte digit[KEEP]; } Decimal;
static void expand_decimal(Decimal *d,U m,int e) {
    Big a={{m%BASE10,m/BASE10},m>=BASE10 ? 2 : 1};
    int places=e<0 ? -e : 0;
    while (e>=28) { scale(&a,1u<<28,0); e-=28; }
    if (e>0) scale(&a,1u<<e,0);
    while (e<=-12) { scale(&a,244140625,0); e+=12; }
    while (e<0) { scale(&a,5,0); ++e; }
    d->n=0;
    for (int i=a.n-1;i>=0;--i) {
        unsigned v=a.limb[i];
        for (unsigned div=100000000;div;div/=10) {
            if (v>=div || d->n) d->digit[d->n++]=v/div;
            v%=div;
        }
    }
    d->exp=d->n-1-places;
    while (!d->digit[d->n-1]) --d->n;
}
static int decimal_order(const Decimal *a,const Decimal *b) {
    if (a->exp!=b->exp) return a->exp-b->exp;
    int n=a->n<b->n ? a->n : b->n;
    int cmp=memcmp(a->digit,b->digit,n);
    return cmp ? cmp : a->n-b->n;
}
static void bump(Decimal *d) {
    while (d->n && d->digit[d->n-1]==9) --d->n;
    if (d->n) ++d->digit[d->n-1];
    else { d->digit[0]=1; d->n=1; ++d->exp; }
}

// Choose the nearest shortest decimal in the rounding interval. Exact
// powers of two above the normal minimum have a closer lower neighbor.
static void shortest(Decimal *d,U bits) {
    int field=bits>>52;
    U m=(bits&(ONE52-1))+(field ? ONE52 : 0);
    int e=(field ? field : 1)-1075;
    expand_decimal(d,m,e);
    if (d->n==1) return;
    Decimal low,high,up;
    expand_decimal(&low,4*m-(m==ONE52 && field>1 ? 1 : 2),e-2);
    expand_decimal(&high,4*m+2,e-2);
    int full=d->n;
    for (int n=1;n<full && n<=17;++n) {
        d->n=n;
        up.n=n;
        up.exp=d->exp;
        memcpy(up.digit,d->digit,n);
        bump(&up);
        while (!d->digit[d->n-1]) --d->n;
        int down=decimal_order(d,&low)>=(int)(m&1);
        int above=decimal_order(&up,&high)<=-(int)(m&1);
        if (!down && !above) continue;
        int round=d->digit[n]>5 || (d->digit[n]==5 && (n+1<full || (d->digit[n-1]&1)));
        if (!down || (above && round)) {
            d->n=up.n;
            d->exp=up.exp;
            memcpy(d->digit,up.digit,up.n);
        }
        return;
    }
    d->n=full;
}
static void render_real(Node *out,V v) {
    U bits=(U)v.bits;
    if (bits&SIGN64) byte(out,'-');
    bits&=~SIGN64;
    if (!bits) { write_text(out,"0.0"); return; }
    Decimal d;
    shortest(&d,bits);
    if (d.exp < -4 || d.exp>=16) {
        byte(out,'0'+d.digit[0]);
        if (d.n>1) byte(out,'.');
        for (int i=1;i<d.n;++i) byte(out,'0'+d.digit[i]);
        byte(out,'e');
        display(out,integer(d.exp),0,0);
    } else {
        for (int i=0;i<=d.exp || i==0;++i)
            byte(out,'0'+(i<d.n && d.exp>=0 ? d.digit[i] : 0));
        byte(out,'.');
        for (int i=d.exp+1;i<d.n || i==d.exp+1;++i)
            byte(out,'0'+(i>=0 && i<d.n ? d.digit[i] : 0));
    }
}
API V num_parse_float(V input) {
    V v;
    const char *why=parse_real(text(input),&v);
    drop(input);
    return why ? error(why) : ok(v);
}
API V num_format_float(V v) {
    require_tag(v,FLOAT);
    V out=fresh(STRING);
    render_real(node(out),v);
    spend(node(out)->len);
    return out;
}
API V num_float_bits(V v) {
    require_tag(v,FLOAT);
    return integer(v.bits);
}
API V num_to_float(V v) {
    I n=number(v);
    double x=(double)n;
    if (x>=0x1p63 || (I)x!=n) return error("inexact integer");
    return ok(floating(x));
}
API V num_to_int(V v) {
    double x=real(v);
    if (x>=0x1p63 || x< -0x1p63) return error("integer overflow");
    I n=(I)x;
    if ((double)n!=x) return error("fractional float");
    return ok(integer(n));
}

// Both checked_float (used by the interpreter) and lowered operators call
// this function. Comparisons return bool and cannot fail for finite inputs.
enum { FADD, FSUB, FMUL, FDIV, FLT, FLE, FGT, FGE };
static const char *calculate(V a,V b,I op,V *out) {
    double x=real(a),y=real(b);
    if (op==FDIV && y==0) return "division by zero";
    switch (op) {
    case FADD: *out=floating(x+y); break;
    case FSUB: *out=floating(x-y); break;
    case FMUL: *out=floating(x*y); break;
    case FDIV: *out=floating(x/y); break;
    case FLT: *out=boolean_value(x<y); return 0;
    case FLE: *out=boolean_value(x<=y); return 0;
    case FGT: *out=boolean_value(x>y); return 0;
    case FGE: *out=boolean_value(x>=y); return 0;
    default: return "invalid float operation";
    }
    U magnitude=(U)out->bits&~SIGN64;
    if (magnitude>=INF64) return "float overflow";
    if (!magnitude && (op==FMUL || op==FDIV) && x!=0 && y!=0) return "float underflow";
    return 0;
}
API V num_checked_float(V operator,V a,V b) {
    Node *s=text(operator);
    int op=-1;
    if (s->len==1)
        for (int i=0;i<4;++i) if (s->bytes[0]=="+-*/"[i]) op=i;
    drop(operator);
    V v;
    const char *why=calculate(a,b,op,&v);
    return why ? error(why) : ok(v);
}
API V float_op(V a,V b,I op) {
    V v;
    const char *why=calculate(a,b,op,&v);
    if (!why) return v;
    if (same(why,"division by zero")) fault("[R003] ","arithmetic error: division by zero");
    if (same(why,"float underflow")) fault("[R003] ","arithmetic error: float underflow");
    fault("[R003] ","arithmetic error: float overflow");
}
API V negate(V value) {
    if (value.tag==FLOAT) return (V){FLOAT,(I)((U)value.bits^SIGN64)};
    I n=number(value);
    if ((U)n==SIGN64) fault("[R003] ","arithmetic error: integer overflow");
    return integer(-n);
}
