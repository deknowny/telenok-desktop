/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_open_files.h"

#include <algorithm>

#ifndef _WIN32
#include <sys/resource.h>
#endif // !_WIN32

namespace Telenok {
namespace {

// Below OPEN_MAX (10240), macOS may refuse a soft limit above it.
constexpr auto kWantedOpenFiles = uint64_t(8192);

} // namespace

std::optional<uint64_t> OpenFilesLimitToSet(uint64_t soft, uint64_t hard) {
	const auto wanted = std::min(kWantedOpenFiles, hard);
	return (wanted > soft) ? wanted : std::optional<uint64_t>();
}

bool RaiseOpenFilesLimit() {
#ifndef _WIN32
	auto limit = rlimit();
	if (getrlimit(RLIMIT_NOFILE, &limit) != 0) {
		return false;
	}
	const auto wanted = OpenFilesLimitToSet(limit.rlim_cur, limit.rlim_max);
	if (wanted) {
		limit.rlim_cur = rlim_t(*wanted);
		return (setrlimit(RLIMIT_NOFILE, &limit) == 0);
	}
#endif // !_WIN32
	return true;
}

} // namespace Telenok
