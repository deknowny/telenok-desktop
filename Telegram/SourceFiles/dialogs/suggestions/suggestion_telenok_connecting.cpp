/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "dialogs/suggestions/suggestion.h"

#include "dialogs/ui/dialogs_top_bar_suggestion_content.h"
#include "lang/lang_keys.h"
#include "telenok/telenok_connecting_notice.h"
#include "ui/text/text_utilities.h"
#include "ui/ui_utility.h"

namespace Dialogs::TopBarSuggestions {
namespace {

bool Available(const Context &context) {
	return context.telenokConnecting();
}

void Activate(ActivateArgs args) {
	// Its own card, not the shared one: it is not to be pressed.
	const auto content = Ui::CreateChild<TopBarSuggestionContent>(
		args.context.parent.get());
	content->setAttribute(Qt::WA_TransparentForMouseEvents);
	content->setCollapseProgress(args.context.childListShown());
	content->setRightIcon(TopBarSuggestionContent::RightIcon::None);
	content->setLeadingWidget(Telenok::CreateConnectingNoticeIcon(content));
	content->setContent(
		tr::lng_telenok_connecting_title(tr::now, tr::bold),
		tr::lng_telenok_connecting_about(
			tr::now,
			TextWithEntities::Simple));
	args.done(content, [content] { content->prepareCollapseSnapshot(); });
}

} // namespace

Spec MakeTelenokConnectingSpec() {
	return {
		.priority = Priority::TelenokConnecting,
		.available = Available,
		.activate = Activate,
	};
}

} // namespace Dialogs::TopBarSuggestions
