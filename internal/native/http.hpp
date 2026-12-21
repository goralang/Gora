// HTTP/1.x origin-form requests. One response per connection, including
// errors. Reject ambiguous framing before dispatching any application code.
namespace web {
using Strings = std::vector<string>;
static void expect(bool ok) { if (!ok) throw ProtocolError{400}; }
static string_view trimOWS(string_view s) {
    auto i = s.find_first_not_of(" \t");
    return i == string_view::npos ? string_view{} : s.substr(i,s.find_last_not_of(" \t")-i+1);
}
static bool token(string_view s) {
    if (s.empty()) return false;
    for (char c : s)
        if (!Html::ident(c) && string_view("!#$%&'*+-.^_`|~").find(c) == string_view::npos) return false;
    return true;
}
static size_t parseSize(string_view s, int base) {
    size_t n = 0;
    expect(!s.empty());
    auto end = s.data()+s.size();
    auto parsed = std::from_chars(s.data(),end,n,base);
    expect(parsed.ec == std::errc{} && parsed.ptr == end);
    return n;
}
static Strings segments(string_view path) {
    Strings out;
    if (path == "/") return out;
    size_t pos = 1;
    for (;;) {
        size_t end = path.find('/',pos);
        auto part = path.substr(pos,end-pos);
        string decoded;
        for (size_t i = 0; i < part.size(); ++i) {
            if (part[i] == '%') {
                expect(i+2 < part.size());
                decoded += char(parseSize(part.substr(i+1,2),16));
                i += 2;
            } else decoded += part[i];
        }
        expect(valid(decoded));
        out.push_back(std::move(decoded));
        if (end == string_view::npos) return out;
        pos = end+1;
    }
}

// Clean literal path segments before percent decoding. An escaped slash is
// data inside one segment, never a separator or a new destination host.
static string redirectPath(string_view raw) {
    std::vector<string_view> parts;
    for (size_t pos = 1; pos < raw.size();) {
        size_t slash = raw.find('/',pos);
        auto part = raw.substr(pos,slash-pos);
        if (part == "..") {
            if (!parts.empty()) parts.pop_back();
        } else if (!part.empty() && part != ".") parts.push_back(part);
        if (slash == string_view::npos) break;
        pos = slash+1;
    }
    string clean;
    for (auto part : parts) {
        clean += '/';
        clean += part;
    }
    if (clean.empty() || raw.back() == '/') clean += '/';
    return clean == raw ? "" : clean;
}

struct Message : Tasks {
    Connection& conn;
    string method, redirect, target;
    Strings path;
    std::unordered_map<string,Strings> headers;
    bool chunked = false, continued = false, reading = false;
    size_t length = 0;
    V cached;
    explicit Message(Connection& c): Tasks(c.socket), conn(c) {}

    void header(const string& line, bool trailer) {
        auto at = line.find(':');
        expect(at != string::npos && token(string_view(line).substr(0,at)));
        string key = Html::asciiLower(line.substr(0,at));
        auto value = trimOWS(string_view(line).substr(at+1));
        for (unsigned char c : value) expect((c >= 32 && c != 127) || c == '\t');
        if (trailer) {
            expect(key != "content-length" && key != "transfer-encoding" && key != "host");
        } else headers[key].emplace_back(value);
    }
    void parse() {
        string line = conn.line();
        auto a = line.find(' '), b = line.rfind(' ');
        expect(a < b && b-a > 1);
        method = line.substr(0,a);
        expect(token(method));
        target = line.substr(a+1,b-a-1);
        expect(target[0]=='/');
        for (unsigned char c : target) expect(c > 32 && c != 127 && c != '#');
        expect(target.find('\\') == string::npos);
        auto query = target.find('?');
        auto raw = target.substr(0,query);
        path = segments(raw);
        redirect = redirectPath(raw);
        if (!redirect.empty() && query != string::npos) redirect += target.substr(query);
        bool http11 = line.substr(b+1) == "HTTP/1.1";
        if (!http11 && line.substr(b+1) != "HTTP/1.0") throw ProtocolError{505};
        for (;;) {
            line = conn.line();
            if (line.empty()) break;
            header(line,false);
        }
        auto& host = headers["host"];
        expect(host.size() <= 1 && (!http11 || !host.empty()));
        if (!host.empty()) expect(!host[0].empty() && host[0].find_first_of(" \t,/@\\") == string::npos);
        auto& sizes = headers["content-length"];
        auto& encodings = headers["transfer-encoding"];
        expect(sizes.size() <= 1 && encodings.size() <= 1);
        chunked = !encodings.empty();
        if (chunked) expect(http11 && sizes.empty() && Html::asciiLower(encodings[0]) == "chunked");
        if (!sizes.empty()) length = parseSize(sizes[0],10);
        auto& wishes = headers["expect"];
        if (!wishes.empty()) {
            if (!http11 || wishes.size()!=1 || Html::asciiLower(wishes[0])!="100-continue")
                throw ProtocolError{417};
            continued = length || chunked;
        }
    }
    V readBody() override {
        require(!worker);
        if (cached.kind == Input) return cached;
        reading = true;
        constexpr size_t maxBody = 1 << 20;
        if (length > maxBody) throw ProtocolError{413};
        if (continued) conn.write("HTTP/1.1 100 Continue\r\n\r\n");
        string body;
        if (chunked) {
            for (;;) {
                string line = conn.line();
                for (unsigned char c : line) expect(c >= 32 && c != 127);
                size_t n = parseSize(string_view(line).substr(0,line.find(';')),16);
                if (!n) break;
                if (n > maxBody-body.size()) throw ProtocolError{413};
                conn.read(body,n);
                expect(conn.line().empty());
            }
            for (;;) {
                string line = conn.line();
                if (line.empty()) break;
                header(line,true);
            }
        } else conn.read(body,length);
        bodySize = body.size();
        cached = Decoder{body}.parse();
        return cached;
    }
};

static Response json(int status, const V& v) {
    require(v.kind == Object || v.kind == Record || v.kind == Input);
    string body;
    display(body,v,true);
    require(body.size() <= limit);
    if (v.kind == Record)
        for (const auto& x : v.node->items)
            if (x.kind == Record) { spend(body.size()); break; }
    return {status,std::move(body)};
}
static Response html(int status, const string& pattern, V fields) {
    require(fields.kind == Object);
    fields.kind = Dict;
    V page = renderHTML({str(pattern),fields});
    require(page.n);
    const auto& text = asText(page.node->items[0]);
    spend(text.size());
    return {status,text,"text/html; charset=utf-8"};
}
static Response failure(int status) {
    const char* message = status == 400 ? "invalid JSON object or field" :
                          status == 413 ? "request body too large" :
                          status == 504 ? "channel timeout" : "internal server error";
    return {status,string("{\"error\":\"")+message+"\"}"};
}

struct Route {
    string method;
    Strings parts;
    size_t specificity = 0;
    Files files;
    Response (*handler)(const V&) = nullptr;
    Route(const string& pattern, Files data): method("GET"), files(std::move(data)) {
        parts = segments(string_view(pattern).substr(4));
        parts.pop_back(); // the checked {file...} suffix
        specificity = parts.size();
    }
    Route(const string& pattern, Response (*fn)(const V&)): handler(fn) {
        auto i = pattern.find(' ');
        method = pattern.substr(0,i);
        auto path = pattern.substr(i+1);
        parts = segments(path == "/{$}" ? "/" : path);
        specificity = 1;
        for (const auto& part : parts) if (part[0] != '{') ++specificity;
    }
    bool matches(const Strings& path) const {
        if (!handler) return path.size() > parts.size() && std::equal(parts.begin(),parts.end(),path.begin());
        if (parts.size() != path.size()) return false;
        for (size_t i = 0; i < path.size(); ++i) {
            if (path[i].empty()) return false;
            if (parts[i][0]!='{' && parts[i]!=path[i]) return false;
        }
        return true;
    }
    Response invoke(Message& msg, string& extra) const {
        if (!handler) {
            string name;
            for (size_t i = parts.size(); i < msg.path.size(); ++i) {
                if (i > parts.size()) name += '/';
                name += msg.path[i];
            }
            auto it = files.find(name);
            if (it == files.end()) {
                extra += "X-Content-Type-Options: nosniff\r\n";
                return {404,"404 page not found\n","text/plain; charset=utf-8"};
            }
            auto& range = msg.headers["range"];
            return serveFile(name,it->second,range.size()==1 && !msg.headers.count("if-range") ? range[0] : "",extra);
        }
        V req = composite(Request);
        for (size_t i = 0; i < parts.size(); ++i) {
            const auto& part = parts[i];
            if (part[0]=='{') put(*req.node,part.substr(1,part.size()-2),str(msg.path[i]));
        }
        struct Scope {
            explicit Scope(Message& msg) { active = &msg; }
            ~Scope() { active = nullptr; }
        } scope(msg);
        try {
            auto response = handler(req);
            msg.finish();
            if (msg.status) return failure(msg.status);
            return response;
        } catch (Cancelled&) {
            msg.finish();
            return failure(msg.status ? msg.status : 500);
        } catch (...) {
            msg.finish();
            throw;
        }
    }
};
static bool permittedHeaders(const Strings& values) {
    for (auto& line : values) {
        string_view s(line);
        for (;;) {
            size_t end = s.find(',');
            if (Html::asciiLower(trimOWS(s.substr(0,end))) != "content-type") return false;
            if (end == string_view::npos) break;
            s.remove_prefix(end+1);
        }
    }
    return true;
}

struct Router {
    std::vector<Route> routes;
    Strings origins;

    // The compiler has already rejected ambiguous patterns. Among matches,
    // the one with the most literal segments is strictly more specific.
    const Route* find(const Strings& path, string_view method, string& allow) const {
        if (method == "HEAD") method = "GET";
        const Route* best = nullptr;
        bool get = false, post = false;
        for (const auto& route : routes) {
            if (!route.matches(path)) continue;
            if (route.method == "GET") get = true;
            if (route.method == "POST") post = true;
            if (route.method == method && (!best || best->specificity < route.specificity))
                best = &route;
        }
        if (get) allow = "GET, HEAD";
        if (post) allow += get ? ", POST" : "POST";
        return best;
    }
    Response dispatch(Message& msg, string& extra) const {
        string allow;
        if (!origins.empty()) {
            extra = "Vary: Origin\r\n";
            auto& src = msg.headers["origin"];
            bool ok = src.size()==1 && std::find(origins.begin(),origins.end(),src[0])!=origins.end();
            if (msg.method=="OPTIONS") {
                extra += "Vary: Access-Control-Request-Method\r\nVary: Access-Control-Request-Headers\r\n";
                auto& methods = msg.headers["access-control-request-method"];
                auto& names = msg.headers["access-control-request-headers"];
                if (!src.empty() && !methods.empty()) {
                    if (!ok || !msg.redirect.empty() || methods.size()!=1 || !find(msg.path,methods[0],allow) || !permittedHeaders(names))
                        return {403,"",""};
                    extra += "Access-Control-Allow-Origin: "+src[0]+"\r\nAccess-Control-Allow-Methods: "+methods[0]+"\r\n";
                    if (!names.empty()) extra += "Access-Control-Allow-Headers: Content-Type\r\n";
                    return {204,"",""};
                }
            }
            if (ok) extra += "Access-Control-Allow-Origin: "+src[0]+"\r\n";
        }
        const Route* match = find(msg.path,msg.method,allow);
        if (!match && msg.redirect.empty() && (msg.method=="GET" || msg.method=="HEAD")) {
            for (const auto& route : routes) {
                if (!route.handler && route.parts == msg.path) {
                    msg.redirect = msg.target;
                    msg.redirect.insert(std::min(msg.target.find('?'),msg.target.size()),"/");
                    break;
                }
            }
        }
        if (!msg.redirect.empty()) {
            // Preserve the original method and body when normalizing POST.
            string location, escaped;
            for (unsigned char c : msg.redirect) {
                if (c < 128) location += char(c);
                else {
                    const char* digits = "0123456789ABCDEF";
                    location += '%';
                    location += digits[c>>4];
                    location += digits[c&15];
                }
                switch (c) {
                case '&': escaped += "&amp;"; break;
                case '<': escaped += "&lt;"; break;
                case '>': escaped += "&gt;"; break;
                case '"': escaped += "&#34;"; break;
                case '\'': escaped += "&#39;"; break;
                default: escaped += char(c);
                }
            }
            extra += "Location: "+location+"\r\n";
            if (msg.method != "GET" && msg.method != "HEAD") return {307,"",""};
            return {307,"<a href=\""+escaped+"\">Temporary Redirect</a>.\n\n","text/html; charset=utf-8"};
        }
        if (match) return match->invoke(msg,extra);
        extra += "X-Content-Type-Options: nosniff\r\n";
        if (allow.empty()) return {404,"404 page not found\n","text/plain; charset=utf-8"};
        extra += "Allow: "+allow+"\r\n";
        return {405,"Method Not Allowed\n","text/plain; charset=utf-8"};
    }
};

static const char* reason(int status) {
    switch (status) {
    case 200: return "OK";
    case 201: return "Created";
    case 202: return "Accepted";
    case 206: return "Partial Content";
    case 204: return "No Content";
    case 301: return "Moved Permanently";
    case 302: return "Found";
    case 307: return "Temporary Redirect";
    case 400: return "Bad Request";
    case 401: return "Unauthorized";
    case 403: return "Forbidden";
    case 404: return "Not Found";
    case 405: return "Method Not Allowed";
    case 408: return "Request Timeout";
    case 409: return "Conflict";
    case 413: return "Request Entity Too Large";
    case 416: return "Range Not Satisfiable";
    case 417: return "Expectation Failed";
    case 422: return "Unprocessable Entity";
    case 429: return "Too Many Requests";
    case 431: return "Request Header Fields Too Large";
    case 500: return "Internal Server Error";
    case 503: return "Service Unavailable";
    case 504: return "Gateway Timeout";
    case 505: return "HTTP Version Not Supported";
    default: return "";
    }
}

static void serveOne(const Router& router, const Socket& client) {
    client.timeout(SO_RCVTIMEO,10000);
    client.timeout(SO_SNDTIMEO,15000);
    Connection conn{client};
    Message message(conn);
    Response reply;
    string extra;
    try {
        message.parse();
        reply = router.dispatch(message,extra);
    } catch (const Disconnected&) {
        return;
    } catch (const ProtocolError& e) {
        if (e.status == 504 || e.status == 413 || (e.status == 400 && message.reading)) reply = failure(e.status);
        else reply = {e.status,reason(e.status),"text/plain; charset=utf-8"};
    } catch (const BadInput&) {
        reply = failure(400);
    } catch (...) {
        reply = failure(500);
    }
    string head = "HTTP/1.1 "+std::to_string(reply.status)+" "+reason(reply.status)+"\r\nConnection: close\r\n";
    if (!reply.type.empty()) head += "Content-Type: "+reply.type+"\r\n";
    if (reply.status != 204) head += "Content-Length: "+std::to_string(reply.body.size())+"\r\n";
    conn.write(head+extra+"\r\n");
    if (message.method != "HEAD") conn.write(reply.body);
    conn.finish();
}

static int serve(int port, const Router& router) {
    Socket listener(invalid);
    try { listener.bindPort(port); }
    catch (Failure&) {
        std::fprintf(stderr,"gorac: cannot listen on port %d\n",port);
        return 1;
    }
    auto work = [&] {
        for (;;) {
            Socket client(accept(listener.fd,nullptr,nullptr));
            if (client.fd == invalid) {
                if (!interrupted()) std::this_thread::sleep_for(std::chrono::milliseconds(50));
                continue;
            }
            try { serveOne(router,client); }
            catch (...) { /* A peer or write failure affects only this connection. */ }
        }
    };
    // The main thread also serves, even when the OS denies another worker.
    std::vector<std::thread> workers;
    workers.reserve(7);
    for (int i=0; i<7; ++i) {
        try { workers.emplace_back(work); }
        catch (const std::system_error&) { break; }
    }
    work();
    for (auto& t : workers) t.join();
    return 0;
}
}
