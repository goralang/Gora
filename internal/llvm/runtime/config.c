// CLI configuration primitives. All errors are fixed messages: no key,
// environment value, absolute file name or input fragment is interpolated.
extern int os_windows(void);
extern const char *os_env(char *,int,char **);
extern const char *os_cwd(char **,int);
extern int os_inspect(char *,const char **);
extern I os_size(void *);
extern const char *os_write_text(char *,const Byte *,int);
enum { ENV_NAME_MAX=1024, ENV_VALUE_MAX=16384, PATH_BYTES=32768 };

static V environment(V key,int test) {
    const char *why=0;
    char *value=0;
    if (key.tag!=STRING || !node(key)->len) why="invalid environment name";
    else {
        Node *s=node(key);
        if (s->len>ENV_NAME_MAX) why="environment name too long";
        for (I i=0;!why && i<s->len;++i)
            if (!s->bytes[i] || s->bytes[i]=='=') why="invalid environment name";
        if (!why) {
            char *name=path_name(s);
            why=os_env(name,ENV_VALUE_MAX,&value);
            free(name);
        }
    }
    drop(key);
    if (why) return error(why);
    if (!value) return test ? ok(boolean_value(0)) : error("environment variable not found");
    Node raw={.bytes=(Byte *)value,.len=length(value)};
    if (raw.len>ENV_VALUE_MAX) why="environment value too large";
    else if (!valid(&raw)) why="invalid UTF-8";
    V out=why ? error(why) : ok(test ? boolean_value(1) : literal(value,raw.len));
    free(value);
    return out;
}
API V env_get(V key) { return environment(key,0); }
API V env_has(V key) { return environment(key,1); }

// A private copy with native separators mapped to '/'. Never rewrite the
// caller's string or collapse '..' before passing a path to the filesystem.
static int windows_name(Byte *p,I n) {
    if (!n || p[n-1]=='.' || p[n-1]==' ') return 0;
    I end=0;
    while (end<n && p[end]!='.') ++end;
    while (end && p[end-1]==' ') --end;
    if (end==3 || end==4) {
        int a=p[0]|32,b=p[1]|32,c=p[2]|32;
        if (end==3 && ((a=='c' && b=='o' && c=='n') || (a=='p' && b=='r' && c=='n') ||
                       (a=='a' && b=='u' && c=='x') || (a=='n' && b=='u' && c=='l'))) return 0;
        if (end==4 && p[3]>='1' && p[3]<='9' &&
            ((a=='c' && b=='o' && c=='m') || (a=='l' && b=='p' && c=='t'))) return 0;
    }
    return 1;
}
static const char *prepare_path(Node *s,I *root) {
    Byte *p=s->bytes;
    I n=s->len;
    *root=0;
    if (!n) return "empty path";
    if (n>PATH_BYTES) return "path too long";
    int win=os_windows();
    for (I i=0;i<n;++i) {
        int c=p[i];
        if (!c) return "invalid path";
        if (!win) continue;
        if (c=='\\') p[i]='/';
        if (c<32 || c=='<' || c=='>' || c=='"' || c=='|' || c=='?' ||
            c=='*' || (c==':' && i!=1)) return "invalid path";
    }
    if (!win) {
        *root=p[0]=='/';
        return 0;
    }
    if (drive(s)) *root=3;
    else if (n>=2 && p[1]==':') return "invalid path";
    else if (p[0]=='/') {
        // A UNC server and share form one indivisible root.
        if (n<2 || p[1]!='/') return "invalid path";
        I i=2;
        for (int part=0;part<2;++part) {
            if (i>=n) return "invalid path";
            I start=i;
            while (i<n && p[i]!='/') ++i;
            if (!windows_name(p+start,i-start)) return "invalid path";
            *root=i++;
        }
    }
    for (I i=*root;i<n;) {
        I start=i;
        while (i<n && p[i]!='/') ++i;
        I k=i-start;
        if (k && !(k==1 && p[start]=='.') && !(k==2 && p[start]=='.' && p[start+1]=='.')
            && !windows_name(p+start,k)) return "invalid path";
        ++i;
    }
    return 0;
}
static const char *copy_path(V input,V *copy,I *root) {
    if (input.tag!=STRING) return "expected a file path";
    Node *s=node(input);
    if (s->len>PATH_BYTES) return "path too long";
    *copy=part(s,0,s->len);
    return prepare_path(node(*copy),root);
}
static const char *working_path(V *copy,I *root) {
    char *cwd=0;
    const char *why=os_cwd(&cwd,PATH_BYTES);
    if (!why) {
        *copy=name_of(cwd);
        why=valid(node(*copy)) ? prepare_path(node(*copy),root) : "invalid UTF-8";
    }
    free(cwd);
    return why;
}
static I last_component(Node *s,I root) {
    I i=s->len;
    while (i>root && s->bytes[i-1]!='/') --i;
    return i;
}
static I parent_end(I start,I root) { return start>root ? start-1 : root; }

// Scan only newly appended segments and the ones removed by '..'. The
// total work stays linear even for a long sequence of parent components.
static void append_path(Node *out,I root,Node *path,I off) {
    for (I i=off;i<path->len;) {
        I start=i;
        while (i<path->len && path->bytes[i]!='/') ++i;
        Byte *p=path->bytes+start;
        I n=i++-start;
        if (!n || (n==1 && *p=='.')) continue;
        if (n==2 && p[0]=='.' && p[1]=='.') {
            I prev=last_component(out,root);
            if (out->len>root && !(out->len-prev==2 && !memcmp(out->bytes+prev,"..",2))) {
                out->len=parent_end(prev,root);
                continue;
            }
            if (root) continue;
        }
        if (out->len && out->bytes[out->len-1]!='/') byte(out,'/');
        add(out,p,n);
    }
}
enum { CLEAN, JOIN, DIR, BASE, EXT, ABSOLUTE, IS_ABS, CWD };
static V path_op(int op,V left,V right) {
    V a={0},b={0},out=fresh(STRING);
    I root=0,second=0;
    const char *why=op==CWD ? working_path(&a,&root) : copy_path(left,&a,&root);
    if (!why && op==JOIN) {
        why=copy_path(right,&b,&second);
        if (!why && second) why="expected a relative path";
    } else if (!why && op==ABSOLUTE && !root) {
        b=a;
        a=(V){0};
        why=working_path(&a,&root);
    }
    if (!why) {
        Node *s=node(out);
        add(s,node(a)->bytes,root);
        append_path(s,root,node(a),root);
        if (b.tag) append_path(s,root,node(b),0);
        if (!s->len) byte(s,'.');
        I start=last_component(s,root);
        if (s->len>PATH_BYTES) why="path too long";
        else if (op==IS_ABS) { drop(out); out=boolean_value(root!=0); }
        else if (op==DIR) {
            s->len=parent_end(start,root);
            if (!s->len) byte(s,'.');
        } else if (op==BASE || op==EXT) {
            if (op==EXT) {
                I i=s->len;
                while (i>start && s->bytes[i-1]!='.') --i;
                start=i>start+1 && i<s->len ? i-1 : s->len;
            }
            V tail=part(s,start,s->len);
            drop(out);
            out=tail;
        }
    }
    drop(a); drop(b); drop(left); drop(right);
    if (why) { drop(out); return error(why); }
    return ok(out);
}
API V path_clean(V path) { return path_op(CLEAN,path,(V){0}); }
API V path_join(V base,V rel) { return path_op(JOIN,base,rel); }
API V path_dir(V path) { return path_op(DIR,path,(V){0}); }
API V path_base(V path) { return path_op(BASE,path,(V){0}); }
API V path_ext(V path) { return path_op(EXT,path,(V){0}); }
API V path_abs(V path) { return path_op(ABSOLUTE,path,(V){0}); }
API V path_is_abs(V path) { return path_op(IS_ABS,path,(V){0}); }
API V path_cwd(void) { return path_op(CWD,(V){0},(V){0}); }

enum { KIND, EXISTS, SIZE, READ_TEXT, WRITE_TEXT };
static V file_op(int op,V path,V data) {
    V copy={0},out={0};
    I root;
    const char *why=copy_path(path,&copy,&root);
    char *name=why ? 0 : path_name(node(copy));
    if (!why && op==WRITE_TEXT) {
        if (data.tag!=STRING) why="expected text";
        else why=os_write_text(name,node(data)->bytes,node(data)->len);
    } else if (!why) {
        int k=os_inspect(name,&why);
        if (op==EXISTS) {
            if (why && same(why,"file not found")) why=0;
            out=boolean_value(k!=0);
        } else if (!why && op==KIND) out=name_of(k==1 ? "file" : k==2 ? "directory" : "other");
        else if (!why && k!=1) why="expected a regular file";
        else if (!why && op==SIZE) {
            void *h=os_open(name,&why);
            if (h) {
                I n=os_size(h);
                os_close(h);
                if (n<0) why="cannot read file size";
                else out=integer(n);
            }
        } else if (!why) {
            out=fresh(STRING);
            why=read_bounded(name,node(out),data.bits,1);
            if (!why && !valid(node(out))) why="invalid UTF-8";
        }
    }
    free(name);
    drop(copy); drop(path); drop(data);
    if (why) { drop(out); return error(why); }
    return ok(out);
}
API V fs_exists(V path) { return file_op(EXISTS,path,(V){0}); }
API V fs_kind(V path) { return file_op(KIND,path,(V){0}); }
API V fs_size(V path) { return file_op(SIZE,path,(V){0}); }
API V fs_read_text(V path) { return file_op(READ_TEXT,path,integer(LIMIT)); }
API V fs_write_text(V path,V text) { return file_op(WRITE_TEXT,path,text); }
API V fs_read_limit(V path,V count) {
    if (count.tag==INT && count.bits>=0 && count.bits<=LIMIT) return file_op(READ_TEXT,path,count);
    drop(path); drop(count);
    return error("invalid byte count");
}
