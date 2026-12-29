// Threads that wait for work. run(n, job) calls job(0) ... job(n - 1), each once, on whichever thread is free.
#pragma once

#include <atomic>
#include <condition_variable>
#include <cstddef>
#include <functional>
#include <mutex>
#include <thread>
#include <vector>

namespace nsoromma {

class Pool {
public:
    explicit Pool(int threads) {
        for (int i = 1; i < threads; ++i) workers_.emplace_back([this] { work(); });
    }

    ~Pool() {
        {
            std::lock_guard lock(mutex_);
            stop_ = true;
        }
        wake_.notify_all();
        for (auto& worker : workers_) worker.join();
    }

    Pool(const Pool&) = delete;
    Pool& operator=(const Pool&) = delete;

    std::size_t threads() const { return workers_.size() + 1; }

    void run(std::size_t jobs, const std::function<void(std::size_t)>& job) {
        if (workers_.empty() || jobs < 2) {
            for (std::size_t i = 0; i < jobs; ++i) job(i);
            return;
        }
        {
            std::lock_guard lock(mutex_);
            job_ = &job;
            jobs_ = jobs;
            next_ = 0;
            busy_ = workers_.size();
            ++round_;
        }
        wake_.notify_all();
        take(job, jobs);
        std::unique_lock lock(mutex_);
        done_.wait(lock, [this] { return busy_ == 0; });
    }

private:
    void take(const std::function<void(std::size_t)>& job, std::size_t jobs) {
        for (std::size_t i; (i = next_.fetch_add(1, std::memory_order_relaxed)) < jobs;) job(i);
    }

    void work() {
        std::size_t seen = 0;
        std::unique_lock lock(mutex_);
        while (true) {
            wake_.wait(lock, [&] { return stop_ || round_ != seen; });
            if (stop_) return;
            seen = round_;
            const auto* job = job_;
            const std::size_t jobs = jobs_;
            lock.unlock();
            take(*job, jobs);
            lock.lock();
            if (--busy_ == 0) done_.notify_one();
        }
    }

    std::vector<std::thread> workers_;
    std::mutex mutex_;
    std::condition_variable wake_, done_;
    const std::function<void(std::size_t)>* job_ = nullptr;
    std::size_t jobs_ = 0, busy_ = 0, round_ = 0;
    std::atomic<std::size_t> next_{0};
    bool stop_ = false;
};

}  // namespace nsoromma
