#pragma once
// A small parallel-for over indices, built on std::thread.

#include <cstddef>
#include <functional>

namespace cdm {

/// Worker count used when none is given: the CDM_THREADS environment variable
/// if set, otherwise the smaller of 4 and the hardware thread count.
unsigned default_threads();

/// Call fn(i) once for every i in [0, n), spread over worker threads.
/// fn must be safe to call concurrently for different i. The first exception
/// thrown by any call is rethrown here after all workers have stopped.
void parallel_for(std::size_t n, const std::function<void(std::size_t)>& fn, unsigned threads = default_threads());

}  // namespace cdm
