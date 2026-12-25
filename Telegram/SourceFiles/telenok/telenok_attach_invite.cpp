/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_attach_invite.h"

#include "core/application.h"
#include "core/click_handler_types.h"
#include "core/core_settings.h"
#include "lang/lang_keys.h"
#include "telenok/telenok_links.h"
#include "window/window_session_controller.h"

namespace Telenok {
namespace {

constexpr auto kHiddenPref = "telenok_attach_invite_hidden";

} // namespace

bool AttachInviteShown() {
	return !Core::App().settings().readPref<bool>(kHiddenPref);
}

void SetAttachInviteShown(bool shown) {
	Core::App().settings().writePref<bool>(kHiddenPref, !shown);
}

void ChooseWhoToInvite(not_null<Window::SessionController*> controller) {
	const auto encoded = [](const QString &text) {
		return QString::fromLatin1(QUrl::toPercentEncoding(text));
	};
	UrlClickHandler::Open(
		u"tg://msg_url?url=%1&text=%2"_q.arg(
			encoded(SiteUrl()),
			encoded(tr::lng_telenok_attach_invite_text(tr::now))),
		QVariant::fromValue(ClickHandlerContext{
			.sessionWindow = base::make_weak(controller),
		}));
}

} // namespace Telenok
