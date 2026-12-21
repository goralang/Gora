#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <iterator>
#include <memory>
#include <string>
#include <string_view>
#include <unordered_map>
#include <utility>
#include <vector>

using std::string;
using std::string_view;
using std::size_t;
using std::int64_t;

constexpr size_t limit = 16u << 20;
struct Failure {};
struct Exit { int code; };
static void require(bool valid) { if (!valid) throw Failure{}; }

enum Kind { None, Int, Bool, String, Array, Dict, Record, Object, Result, Request, Input, JSONNumber, Channel };
struct Node;
struct V {
    Kind kind = None;
    int64_t n = 0;
    std::shared_ptr<const string> text;
    std::shared_ptr<Node> node;
};
using List = std::vector<V>;
struct Node {
    List items;
    std::vector<string> names;
    std::unordered_map<string, size_t> index;
    string type;
};

// The server installs one context for a handler invocation. CLI programs
// and global initialization use the existing per-operation limits.
struct RequestContext {
    std::atomic<size_t> used{0}, calls{0}, iterations{0}, bodySize{0};
    virtual bool nextChannel(const V&, V&) = 0;
    virtual void tick() = 0;
    virtual V readBody() = 0;
};
static thread_local RequestContext* active = nullptr;
static void spend(size_t amount) {
    if (active) {
        require(amount <= limit && active->used.fetch_add(amount) <= limit-amount);
    }
}
struct Frame {
    static inline thread_local unsigned depth = 0;
    Frame() {
        require(depth < 128 && (!active || ++active->calls <= 100000));
        if (active) active->tick();
        ++depth;
    }
    ~Frame() { --depth; }
};

// Compiler-generated string fragments are individually bounded for MSVC.
static string joined(std::initializer_list<string_view> pieces) {
    string out;
    for (auto piece : pieces) out+=piece;
    return out;
}

static V integer(int64_t n) { return V{Int, n}; }
static V boolean(bool b) { return V{Bool, b}; }
static V str(string s) { return V{String, 0, std::make_shared<string>(std::move(s))}; }
static V composite(Kind k) { return V{k, 0, {}, std::make_shared<Node>()}; }
static int64_t number(const V& v) { require(v.kind == Int); return v.n; }
static bool truth(const V& v) { require(v.kind == Bool); return v.n; }
static const string& asText(const V& v) { require(v.kind == String); return *v.text; }
static const List& list(const V& v) { require(v.kind == Array); return v.node->items; }

static V dataKind(const List& a) {
    static const char* names[] = {"none","int","bool","string","array","dict","record","object","result","request","object","number","channel"};
    return str(names[a[0].kind]);
}

static bool matches(const V& v, string_view type) {
    if (type == "int") return v.kind == Int;
    if (type == "bool") return v.kind == Bool;
    if (type == "string") return v.kind == String;
    return v.kind == Record && type == v.node->type;
}

static void assign(V& old, V next) {
    require(old.kind == next.kind && (old.kind != Record || old.node->type == next.node->type));
    old = std::move(next);
}

static V result(bool success, V item) {
    V r = composite(Result);
    r.n = success;
    r.node->items.push_back(std::move(item));
    return r;
}
static V errorText(V item) {
    require(item.kind == String);
    return result(false, std::move(item));
}
static V error(const char* message) { return result(false, str(message)); }
static V matched(V r) { require(r.kind == Result); return r; }
static V checked(V r, string_view ok, string_view err) {
    require(r.kind == Result && matches(r.node->items[0], r.n ? ok : err));
    return r;
}

// Account for every occurrence, including shared subtrees, before expansion.
static void charge(size_t& left, size_t amount) {
    require(amount <= left);
    left -= amount;
}
static void measure(const V& v, size_t& left, int depth) {
    if (v.kind == String) charge(left, v.text->size());
    if (v.kind <= String) return;
    require(depth < 64 && (v.kind == Array || v.kind == Dict || v.kind == Record));
    charge(left, v.node->items.size() * (v.kind == Dict ? 48 : 16));
    for (const auto& name : v.node->names) charge(left, name.size());
    for (const V& child : v.node->items) measure(child, left, depth + 1);
}
static V array(List items) {
    V out = composite(Array);
    out.node->items = std::move(items);
    size_t left = limit;
    measure(out, left, 0);
    spend(limit-left);
    return out;
}
static V dictionary(const List&) { return composite(Dict); }

static void put(Node& node, const string& name, V item) {
    auto inserted = node.index.emplace(name, node.items.size());
    if (inserted.second) {
        node.names.push_back(name);
        node.items.push_back(std::move(item));
    } else {
        node.items[inserted.first->second] = std::move(item);
    }
}
struct Field { const char* name; const char* type; V value; };
static void checkField(const V& v, bool record) {
    if (v.kind <= String || v.kind == Input) return;
    require(v.kind == Array);
    size_t left = limit;
    measure(v, left, 0);
    for (const V& item : v.node->items) {
        if (record) require(item.kind <= String);
        else if (item.kind != Record) checkField(item, false);
    }
}
static V object(const char* type, std::initializer_list<Field> fields) {
    V out = composite(*type ? Record : Object);
    out.node->type = type;
    for (const auto& f : fields) {
        if (*f.type) require(matches(f.value, f.type));
        else checkField(f.value, *type);
        if (active && f.value.kind != Record) {
            if (f.value.kind == Input) spend(active->bodySize);
            else {
                size_t left = limit;
                measure(f.value,left,0);
                spend(limit-left);
            }
        }
        put(*out.node, f.name, f.value);
    }
    return out;
}
static V lookup(const V& v, const string& name, bool strict) {
    auto it = v.node->index.find(name);
    if (it != v.node->index.end()) return v.node->items[it->second];
    require(!strict);
    return {};
}
static V inputField(const V&, const string&, bool);
static V field(const V& v, const string& key) {
    if (v.kind == Input) return inputField(v,key,true);
    if (v.kind == Request) {
        require(active != nullptr);
        if (key == "json") return active->readBody();
        return lookup(v,key,true);
    }
    require(v.kind == Record || v.kind == Object);
    return lookup(v, key, true);
}
static V has(const List& a) {
    require(a[0].kind == Dict);
    return boolean(a[0].node->index.count(asText(a[1])));
}
static V keys(const List& a) {
    require(a[0].kind == Dict);
    List names;
    for (const auto& k : a[0].node->names) names.push_back(str(k));
    return array(std::move(names));
}

// The RHS has already retained its references, including on x[] = x.
// Copy only the modified container when another value observes it.
static void detach(V& v) {
    if (v.node.use_count() > 1) v.node = std::make_shared<Node>(*v.node);
}
static void append(V& v, V item) {
    const auto& items = list(v);
    size_t left = limit;
    charge(left, 16);
    measure(item, left, 1);
    if (items.size() == items.capacity()) charge(left, items.size() * 16);
    spend(limit-left);
    detach(v);
    v.node->items.push_back(std::move(item));
}
static V push(const List& a) {
    List items = list(a[0]);
    items.push_back(a[1]);
    return array(std::move(items));
}
struct Pair { V first, second; };
static void store(V& v, Pair p) {
    size_t left = limit;
    measure(p.second, left, 1);
    if (v.kind == Array) {
        auto i = number(p.first);
        require(i >= 0 && size_t(i) < list(v).size());
        charge(left, 16 * (list(v).size() + 1));
        spend(limit-left);
        detach(v);
        v.node->items[i] = std::move(p.second);
    } else {
        require(v.kind == Dict);
        const string& key = asText(p.first);
        charge(left, 48 + key.size());
        if (v.node.use_count() > 1) charge(left, v.node->items.size() * 48);
        spend(limit-left);
        detach(v);
        put(*v.node, key, std::move(p.second));
    }
}

static V binary(string_view op, Pair p) {
    const V& x = p.first;
    const V& y = p.second;
    if (op == "==" || op == "!=") {
        bool equal = x.kind == y.kind;
        if (x.kind != None && y.kind != None) {
            require(equal && x.kind <= String);
            equal = x.kind == String ? *x.text == *y.text : x.n == y.n;
        }
        return boolean(equal == (op == "=="));
    }
    if (op == "+" && x.kind == String) {
        spend(x.text->size() + asText(y).size());
        return str(*x.text + *y.text);
    }
    int64_t a = number(x), b = number(y), out = 0;
    if (op == "<") return boolean(a < b);
    if (op == ">") return boolean(a > b);
    if (op == "<=") return boolean(a <= b);
    if (op == ">=") return boolean(a >= b);
    if (op == "+") {
        require(b >= 0 ? a <= INT64_MAX-b : a >= INT64_MIN-b);
        out = a+b;
    } else if (op == "-") {
        require(b >= 0 ? a >= INT64_MIN+b : a <= INT64_MAX+b);
        out = a-b;
    } else if (op == "*") {
        if (b > 0) require(a <= INT64_MAX/b && a >= INT64_MIN/b);
        if (b < 0 && a > 0) require(b >= INT64_MIN/a);
        if (b < 0 && a < 0) require(a >= INT64_MAX/b);
        out = a*b;
    } else {
        require(b != 0);
        if (a == INT64_MIN && b == -1) {
            require(op == "%");
            return integer(0);
        }
        out = op == "/" ? a / b : a % b;
    }
    return integer(out);
}
