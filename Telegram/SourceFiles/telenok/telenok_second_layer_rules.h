/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/basic_types.h"

#include <crl/crl_time.h>

namespace Telenok {

// When the box «Telegram isn't responding directly» shows and closes. Looked
// at all the time, not on some step: whatever screen the person is on, a
// window hidden, locked or changed only puts it off.
class SecondLayerRules final {
public:
	struct Signs {
		bool needed = false; // Telegram is closed, nobody agreed yet.
		bool connected = false; // Telegram answers the account in the window.
		bool asking = false; // Connected just now, the answer is on its way.
		bool window = false; // There is one, not locked.
		bool calm = false; // Started a moment ago.
		bool login = false; // It signs in.
		bool shown = false; // The box is there.
	};
	enum class Action {
		None,
		Show,
		Close,
		SayLonger, // Said in the box that the network is slow.
		SayFailed, // Said in the box, with a button to try again.
		CloseTrying, // Over the chats: said in a toast, the chats are free.
	};

	[[nodiscard]] Action check(crl::time now, const Signs &signs);

	void agreed(crl::time now);
	void closedByPerson(); // Without an answer.
	void askedAgain(); // A code, «Next», the notice over the chats.

	[[nodiscard]] bool waits() const {
		return _agreedAt != 0;
	}

	// Nothing comes sooner after the start: a slow network that works looks
	// closed for some seconds, a closed one still does by then. The same on
	// the phones.
	static constexpr auto kCalm = 7 * crl::time(1000);

	static constexpr auto kConnectingTimeout = 15 * crl::time(1000);
	// Where every server answers late a way is found in about a minute, the
	// answer comes up to 104 seconds after the consent.
	static constexpr auto kFailedTimeout = 100 * crl::time(1000);
	// The connection there was is given up first.
	static constexpr auto kReconnecting = crl::time(1000);

	// The data center of a sign in that is over is forgotten in 3 seconds.
	static constexpr auto kAfterLogin = 4 * crl::time(1000);

	// In a slow network every new connection looks closed for some seconds,
	// though Telegram answers: the box that closed by itself would come again
	// and again over the sign in.
	static constexpr auto kAfterAnswer = 60 * crl::time(1000);

private:
	crl::time _loginAt = 0;
	crl::time _agreedAt = 0;
	crl::time _answeredAt = 0; // Since the box closed by itself.
	bool _saidLonger = false;
	bool _saidFailed = false;
	bool _closedLogin = false;
	bool _closedChats = false;

};

} // namespace Telenok
