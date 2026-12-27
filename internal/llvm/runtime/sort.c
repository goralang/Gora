// Stable bottom-up merge of original positions. Keep every V in its
// original owner during the merge, including shared and startup arrays.
static int comes_first(V a, V b, int descending) {
    if (a.tag==INT) return descending ? a.bits>=b.bits : a.bits<=b.bits;
    if (a.tag==FLOAT) return descending ? real(a)>=real(b) : real(a)<=real(b);
    int order=compare(node(a),node(b));
    return descending ? order>=0 : order<=0;
}

static V sorted_array(V values, int descending, int indices) {
    Node *p=get(values,ARRAY);
    I n=p->len;
    if (n) {
        I tag=p->items[0].tag;
        if (tag!=INT && tag!=FLOAT && tag!=STRING) {
            Diagnostic d;
            start_diagnostic(&d,"[R001] ");
            note(&d,"type error: expected int, float or string, got ");
            note(&d,kind_name(tag));
            note(&d," at index 0");
            report_failure(&d);
        }
        require_array(p,tag==INT ? "[int]" : tag==FLOAT ? "[float]" : "[string]",tag);
        // Bound the total length compared on each merge pass, even when
        // many positions reference the same long string and only indices
        // will be returned.
        if (tag==STRING && n>1) {
            I size=LIMIT-measure(values,0,LIMIT);
            if (indices) spend(size-16*n);
        }
    }
    // At most LIMIT/16 elements. Both int buffers together fit in 8 MiB.
    // Track the temporary storage on the heap for request cancellation.
    V out=array(n);
    if (n<2) {
        if (n) fill(out,0,indices ? integer(0) : retain(p->items[0]));
        drop(values);
        return out;
    }
    I bytes=2*n*sizeof(int);
    spend(bytes);
    V work=fresh(BYTES);
    node(work)->bytes=resize(0,bytes);
    int *src=(int *)node(work)->bytes, *dst=src+n;
    for (I i=0; i<n; ++i) src[i]=(int)i;
    for (I width=1; width<n; width*=2) {
        for (I start=0; start<n; start+=2*width) {
            I mid=start+width<n ? start+width : n;
            I end=mid+width<n ? mid+width : n;
            I a=start,b=mid;
            for (I i=start; i<end; ++i) {
                if (shared && !(i&4095)) tick();
                if (b==end || (a<mid && comes_first(p->items[src[a]],p->items[src[b]],descending)))
                    dst[i]=src[a++];
                else
                    dst[i]=src[b++];
            }
        }
        int *tmp=src; src=dst; dst=tmp;
    }
    for (I i=0; i<n; ++i)
        fill(out,i,indices ? integer(src[i]) : retain(p->items[src[i]]));
    drop(work);
    drop(values);
    return out;
}

API V sort_asc(V xs) { return sorted_array(xs,0,0); }
API V sort_desc(V xs) { return sorted_array(xs,1,0); }
API V sort_indices(V xs) { return sorted_array(xs,0,1); }
API V sort_indices_desc(V xs) { return sorted_array(xs,1,1); }
