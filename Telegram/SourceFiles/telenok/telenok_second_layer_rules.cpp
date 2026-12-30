/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_second_layer_rules.h"

namespace Telenok {

SecondLayerRules::Action SecondLayerRules::check(
		crl::time now,
		const Signs &signs) {
	if (signs.login) {
		_loginAt = now;
	}
	if (_answeredAt && !signs.needed) {
		_answeredAt = now;
	}
	if (!signs.shown) {
		_agreedAt = 0;
		_saidLonger = _saidFailed = false;
		if (!signs.needed || !signs.window || signs.calm) {
			return Action::None;
		} else if (signs.login) {
			const auto answered = _answeredAt
				&& (now - _answeredAt < kAfterAnswer);
			return (_closedLogin || answered) ? Action::None : Action::Show;
		}
		// The chats work: some other data center does not, not a reason.
		const auto left = _loginAt && (now - _loginAt < kAfterLogin);
		return (_closedChats || signs.connected || signs.asking || left)
			? Action::None
			: Action::Show;
	} else if (!_agreedAt) {
		if (signs.needed) {
			return Action::None;
		}
		_answeredAt = now;
		return Action::Close;
	}
	const auto passed = now - _agreedAt;
	if (signs.connected && passed >= kReconnecting) {
		return Action::Close;
	} else if (passed < kConnectingTimeout || _saidFailed) {
		return Action::None;
	} else if (!signs.login) {
		return Action::CloseTrying;
	} else if (passed >= kFailedTimeout) {
		_saidFailed = true;
		return Action::SayFailed;
	} else if (_saidLonger) {
		return Action::None;
	}
	_saidLonger = true;
	return Action::SayLonger;
}

void SecondLayerRules::agreed(crl::time now) {
	_agreedAt = now;
	_saidLonger = _saidFailed = false;
}

void SecondLayerRules::closedByPerson() {
	_closedLogin = _closedChats = true;
}

void SecondLayerRules::askedAgain() {
	_closedLogin = _closedChats = false;
	_answeredAt = 0;
}

} // namespace Telenok
