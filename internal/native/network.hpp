// A service owns one listener. Each worker handles at most one connection at
// a time. The descriptor stays with that worker until the reply is complete.
#include <chrono>
#include <thread>
#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#pragma comment(lib, "Ws2_32.lib")
#else
#include <cerrno>
#include <csignal>
#include <netinet/in.h>
#include <sys/socket.h>
#endif

namespace web {
#ifdef _WIN32
using Handle = SOCKET;
constexpr Handle invalid = INVALID_SOCKET;
static bool interrupted() { return WSAGetLastError() == WSAEINTR; }
#else
using Handle = int;
constexpr Handle invalid = -1;
static bool interrupted() { return errno == EINTR; }
#endif

struct Socket {
    Handle fd;
    explicit Socket(Handle h): fd(h) {}
    Socket(const Socket&) = delete;
    Socket& operator=(const Socket&) = delete;
    ~Socket() {
        if (fd == invalid) return;
#ifdef _WIN32
        closesocket(fd);
#else
        close(fd);
#endif
    }
    bool option(int level, int key, int value) const {
        return setsockopt(fd,level,key,reinterpret_cast<const char*>(&value),sizeof value) == 0;
    }
    void timeout(int key, int milliseconds) const {
#ifdef _WIN32
        require(option(SOL_SOCKET,key,milliseconds));
#else
        timeval t{milliseconds/1000, (milliseconds%1000)*1000};
        require(setsockopt(fd,SOL_SOCKET,key,&t,sizeof t) == 0);
#endif
    }
    void bindPort(int port) {
#ifdef _WIN32
        WSADATA data;
        require(WSAStartup(MAKEWORD(2,2),&data) == 0);
#else
        std::signal(SIGPIPE,SIG_IGN);
#endif
        // Prefer a dual-stack listener, including IPv4 loopback clients.
        for (int family : {AF_INET6,AF_INET}) {
            Socket candidate(socket(family,SOCK_STREAM,IPPROTO_TCP));
            if (candidate.fd == invalid) continue;
#ifdef _WIN32
            if (!candidate.option(SOL_SOCKET,SO_EXCLUSIVEADDRUSE,1)) continue;
#else
            if (!candidate.option(SOL_SOCKET,SO_REUSEADDR,1)) continue;
#endif
            if (family == AF_INET6) {
                if (!candidate.option(IPPROTO_IPV6,IPV6_V6ONLY,0)) continue;
                sockaddr_in6 addr{};
                addr.sin6_family = AF_INET6;
                addr.sin6_port = htons(static_cast<unsigned short>(port));
                if (::bind(candidate.fd,reinterpret_cast<sockaddr*>(&addr),sizeof addr)) continue;
            } else {
                sockaddr_in addr{};
                addr.sin_family = AF_INET;
                addr.sin_port = htons(static_cast<unsigned short>(port));
                if (::bind(candidate.fd,reinterpret_cast<sockaddr*>(&addr),sizeof addr)) continue;
            }
            require(listen(candidate.fd,128) == 0);
            std::swap(fd,candidate.fd);
            return;
        }
        throw Failure{};
    }
};

struct Disconnected {};
struct ProtocolError { int status; };
using Clock = std::chrono::steady_clock;

struct Connection {
    const Socket& socket;
    Clock::time_point deadline = Clock::now()+std::chrono::seconds(10);
    string buffer;
    size_t pos = 0;
    size_t overhead = 64*1024;

    void write(string_view data) const {
        auto end = Clock::now()+std::chrono::seconds(15);
        while (!data.empty()) {
            if (Clock::now() >= end) throw Disconnected{};
            auto n = send(socket.fd,data.data(),int(std::min<size_t>(data.size(),65536)),0);
            if (n < 0 && interrupted()) continue;
            if (n <= 0) throw Disconnected{};
            data.remove_prefix(size_t(n));
        }
    }
    void fill() {
        if (pos) { buffer.erase(0,pos); pos = 0; }
        char bytes[8192];
        for (;;) {
            if (Clock::now() >= deadline) throw ProtocolError{408};
            auto n = recv(socket.fd,bytes,sizeof bytes,0);
            if (n < 0 && interrupted()) continue;
            if (n <= 0) throw ProtocolError{400};
            buffer.append(bytes,size_t(n));
            return;
        }
    }
    // Header lines, chunk metadata and trailers share a finite budget.
    string line() {
        size_t scan = pos;
        for (;;) {
            auto end = buffer.find('\n',scan);
            size_t len = (end == string::npos ? buffer.size() : end+1)-pos;
            if (len > overhead) throw ProtocolError{431};
            if (end != string::npos) {
                if (len < 2 || buffer[end-1] != '\r') throw ProtocolError{400};
                string s = buffer.substr(pos,len-2);
                pos += len;
                overhead -= len;
                return s;
            }
            scan = len;
            fill();
        }
    }
    void read(string& body, size_t count) {
        while (count) {
            if (pos == buffer.size()) fill();
            size_t n = std::min(count,buffer.size()-pos);
            body.append(buffer,pos,n);
            pos += n;
            count -= n;
        }
    }
    // A handler can answer without consuming the body. Finish the reply
    // before discarding an in-flight upload, with a short, bounded drain.
    void finish() const {
#ifdef _WIN32
        shutdown(socket.fd,SD_SEND);
#else
        shutdown(socket.fd,SHUT_WR);
#endif
        socket.timeout(SO_RCVTIMEO,200);
        auto end = Clock::now()+std::chrono::milliseconds(200);
        char bytes[8192];
        for (int i = 0; i < 256 && Clock::now() < end; ++i)
            if (recv(socket.fd,bytes,sizeof bytes,0) <= 0) break;
    }
};
}
