/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

namespace Telenok {

// Telenok's own places, where Telegram Desktop points to telegram.org.
[[nodiscard]] QString SupportBotUsername(); // suptelenokbot
[[nodiscard]] QString SupportBotUrl(); // https://t.me/suptelenokbot
[[nodiscard]] QString SiteUrl(); // https://telenok.me
[[nodiscard]] QString SupportPageUrl(); // FAQ and support, in ru or en.
[[nodiscard]] QString PrivacyPageUrl(); // Privacy policy, in ru or en.

// GPL source code of this fork (shown as text while the repo is private).
[[nodiscard]] QString SourceCodeText();

} // namespace Telenok
