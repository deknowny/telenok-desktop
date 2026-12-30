/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/basic_types.h"

#include <crl/crl_time.h>

namespace Telenok::Net {

// When to start mthell's router anew: it runs, the computer has a network,
// and Telegram does not answer (there is no other way out
// of the app than mthell, so what helps is mthell from the beginning).
class RouterWatch final {
public:
	struct Signs {
		bool running = false; // The router should, no proxy of the user's.
		bool online = false; // Some network, not that it leads anywhere.
		bool answered = false; // Telegram, to any of the accounts.
		bool busy = false; // A call goes on.
	};

	// Is called every kCheckInterval, true: start it anew now.
	[[nodiscard]] bool check(crl::time now, const Signs &signs);

	// Another network: what was learned about the last one is over.
	void networkChanged();

	static constexpr auto kCheckInterval = crl::time(10'000);

	// In a slow network a way is found in half a minute, the keys take as
	// long, and after Telegram's first answer the main data center may
	// change: keys once more. A minute was not enough for that. Where
	// Telegram is out of reach for long, starting anew only takes away what
	// mthell is trying: more and more seldom.
	static constexpr auto kFirstPause = 120 * crl::time(1000);
	static constexpr auto kLastPause = 15 * kFirstPause;

	// Answers that last less than this do not make the pause short again.
	static constexpr auto kSteady = 5 * kFirstPause;

private:
	crl::time _checkedAt = 0;
	crl::time _silentSince = 0;
	crl::time _answeredSince = 0;
	crl::time _pause = kFirstPause;

};

} // namespace Telenok::Net
