/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_open_files.h"

#include <algorithm>

#ifndef _WIN32
#include <sys/resource.h>
#include <sys/select.h>
#endif // !_WIN32

namespace Telenok {
namespace {

#ifdef __APPLE__
// WebRTC waits for the sockets of calls with select() on macOS, it cannot
// take a descriptor of FD_SETSIZE and above. On Linux that is epoll.
constexpr auto kWantedOpenFiles = uint64_t(FD_SETSIZE);
#else // __APPLE__
constexpr auto kWantedOpenFiles = uint64_t(8192);
#endif // !__APPLE__

} // namespace

std::optional<uint64_t> OpenFilesLimitToSet(
		uint64_t soft,
		uint64_t hard,
		uint64_t wanted) {
	const auto allowed = std::min(wanted, hard);
	return (allowed > soft) ? allowed : std::optional<uint64_t>();
}

bool RaiseOpenFilesLimit() {
#ifndef _WIN32
	auto limit = rlimit();
	if (getrlimit(RLIMIT_NOFILE, &limit) != 0) {
		return false;
	}
	const auto wanted = OpenFilesLimitToSet(
		limit.rlim_cur,
		limit.rlim_max,
		kWantedOpenFiles);
	if (wanted) {
		limit.rlim_cur = rlim_t(*wanted);
		return (setrlimit(RLIMIT_NOFILE, &limit) == 0);
	}
#endif // !_WIN32
	return true;
}

} // namespace Telenok
