/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include <cstdint>
#include <optional>

// Every account keeps two files of its cache, its threads' wake-ups and its
// sockets open, and all accounts connect at the start, each trying several
// addresses. 100 of them need more than the 256 descriptors macOS gives by
// default and may need more than the 1024 of Linux; a process may ask for more.
namespace Telenok {

// The soft limit to ask for, nullopt when the current one is to be kept.
[[nodiscard]] std::optional<uint64_t> OpenFilesLimitToSet(
	uint64_t soft,
	uint64_t hard,
	uint64_t wanted);

// False when the system refused. Does nothing on Windows, no such limit there.
[[nodiscard]] bool RaiseOpenFilesLimit();

} // namespace Telenok
