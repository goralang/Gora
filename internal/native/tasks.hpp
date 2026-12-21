// One group per request. Channel handles are indexes, so even sending a
// channel through itself cannot keep the group alive past the response.
#include <condition_variable>
#include <deque>
#include <mutex>
#ifndef _WIN32
#include <poll.h>
#endif

namespace web {
struct Cancelled {};
struct Tasks : RequestContext {
    struct Offer { V value; bool taken = false; };
    struct Pipe {
        bool closed = false;
        std::deque<Offer*> pending;
    };
    std::mutex lock;
    std::condition_variable changed;
    std::deque<Pipe> pipes;
    std::vector<std::thread> workers;
    std::atomic<bool> stopped{false};
    int status = 0;
    const Socket& peer;
    const Clock::time_point deadline = Clock::now()+std::chrono::seconds(5);
    explicit Tasks(const Socket& socket): peer(socket) {}

    bool disconnected() const {
#ifdef _WIN32
        WSAPOLLFD fd{peer.fd,POLLRDNORM,0};
        if (WSAPoll(&fd,1,0) <= 0) return false;
#else
        pollfd fd{peer.fd,POLLIN,0};
        if (poll(&fd,1,0) <= 0) return false;
#endif
        if (fd.revents & (POLLERR|POLLHUP)) return true;
        // Only the handler polls the socket, never while parsing the body.
        char byte;
        return recv(peer.fd,&byte,1,MSG_PEEK) == 0;
    }
    void cancel(int error) {
        std::lock_guard<std::mutex> guard(lock);
        if (!status) status = error;
        stopped = true;
        changed.notify_all();
    }
    void finish() {
        cancel(0);
        for (auto& worker : workers) worker.join();
        workers.clear();
    }
    void tick() override {
        if (stopped) throw Cancelled{};
        if (concurrent && Clock::now() >= deadline) throw ProtocolError{504};
    }
    static inline thread_local bool worker = false;
    bool concurrent = false;
    template<class F> void spawn(F fn) {
        require(!worker && workers.size() < 64);
        tick();
        workers.emplace_back([this,fn=std::move(fn)] {
            active = this;
            worker = true;
            try { fn(); }
            catch (Cancelled&) {}
            catch (const BadInput&) { cancel(400); }
            catch (const ProtocolError& e) { cancel(e.status); }
            catch (...) { cancel(500); }
            active = nullptr;
        });
    }
    V channel() {
        spend(sizeof(Pipe));
        std::lock_guard<std::mutex> guard(lock);
        pipes.emplace_back();
        return V{Channel,int64_t(pipes.size()-1)};
    }
    Pipe& pipe(const V& handle) {
        require(handle.kind == Channel && size_t(handle.n) < pipes.size());
        return pipes[size_t(handle.n)];
    }
    void wait(std::unique_lock<std::mutex>& guard) {
        tick();
        if (!worker && disconnected()) throw Disconnected{};
        changed.wait_until(guard,std::min(deadline,Clock::now()+std::chrono::milliseconds(100)));
    }
    void close(const V& handle) {
        std::lock_guard<std::mutex> guard(lock);
        pipe(handle).closed = true;
        changed.notify_all();
    }
    // Every pending offer belongs to a blocked sender. A sender cannot
    // resume until a receiver takes the value or the operation is aborted.
    void send(Pair pair) {
        std::unique_lock<std::mutex> guard(lock);
        auto& ch = pipe(pair.first);
        require(!ch.closed);
        tick();
        Offer offer{std::move(pair.second)};
        ch.pending.push_back(&offer);
        changed.notify_all();
        try {
            while (!offer.taken) {
                require(!ch.closed);
                wait(guard);
            }
        } catch (...) {
            ch.pending.erase(std::find(ch.pending.begin(),ch.pending.end(),&offer));
            throw;
        }
    }
    bool nextChannel(const V& handle, V& value) override {
        std::unique_lock<std::mutex> guard(lock);
        auto& ch = pipe(handle);
        while (ch.pending.empty() && !ch.closed) wait(guard);
        if (ch.closed) return false;
        tick();
        auto offer = ch.pending.front();
        ch.pending.pop_front();
        value = std::move(offer->value);
        offer->taken = true;
        changed.notify_all();
        return true;
    }
    V receive(const V& handle) {
        V v;
        require(nextChannel(handle,v));
        return v;
    }
};
static Tasks& tasks() {
    require(active != nullptr);
    return static_cast<Tasks&>(*active);
}
}
