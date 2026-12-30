/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_links.h"

#include "lang/lang_keys.h"

namespace Telenok {
namespace {

[[nodiscard]] QString SitePage(const QString &page) {
	const auto id = Lang::Id();
	const auto russian = (id == u"ru"_q) || id.startsWith(u"ru-"_q);
	return SiteUrl() + (russian ? u"/ru/"_q : u"/en/"_q) + page;
}

} // namespace

QString SupportBotUsername() {
	return u"suptelenokbot"_q;
}

QString SupportBotUrl() {
	return u"https://t.me/"_q + SupportBotUsername();
}

QString SiteUrl() {
	return u"https://telenok.me"_q;
}

QString SupportPageUrl() {
	return SitePage(u"support"_q);
}

QString PrivacyPageUrl() {
	return SitePage(u"privacy"_q);
}

QString SourceCodeUrl() {
	return u"https://github.com/deknowny/telenok-desktop"_q;
}

} // namespace Telenok
