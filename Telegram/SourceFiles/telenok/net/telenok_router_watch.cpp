/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/net/telenok_router_watch.h"

#include <algorithm>

namespace Telenok::Net {

bool RouterWatch::check(crl::time now, const Signs &signs) {
	// The computer slept: nobody was asked meanwhile.
	const auto slept = _checkedAt && (now - _checkedAt > 3 * kCheckInterval);
	_checkedAt = now;
	if (slept) {
		_silentSince = _answeredSince = 0;
	}
	if (signs.answered) {
		_silentSince = 0;
		if (!_answeredSince) {
			_answeredSince = now;
		} else if (now - _answeredSince >= kSteady) {
			_pause = kFirstPause;
		}
		return false;
	}
	_answeredSince = 0;
	if (!signs.running || !signs.online || signs.busy) {
		_silentSince = 0;
		return false;
	} else if (!_silentSince) {
		_silentSince = now;
		return false;
	} else if (now - _silentSince < _pause) {
		return false;
	}
	_silentSince = now;
	_pause = std::min(2 * _pause, kLastPause);
	return true;
}

void RouterWatch::networkChanged() {
	_silentSince = _answeredSince = 0;
	_pause = kFirstPause;
}

} // namespace Telenok::Net
