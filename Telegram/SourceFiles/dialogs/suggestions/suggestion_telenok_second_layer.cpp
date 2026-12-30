/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "dialogs/suggestions/suggestion.h"

#include "dialogs/ui/dialogs_top_bar_suggestion_content.h"
#include "lang/lang_keys.h"
#include "telenok/net/telenok_local_router.h"
#include "telenok/telenok_second_layer.h"
#include "ui/text/text_utilities.h"
#include "ui/ui_utility.h"

namespace Dialogs::TopBarSuggestions {
namespace {

bool Available(const Context &context) {
	return context.telenokConnecting() && Telenok::Net::OtherRoutesNeeded();
}

void Activate(ActivateArgs args) {
	const auto content = Ui::CreateChild<TopBarSuggestionContent>(
		args.context.parent.get());
	content->setCollapseProgress(args.context.childListShown());
	content->setRightIcon(TopBarSuggestionContent::RightIcon::None);
	content->setContent(
		tr::lng_telenok_layer_notice_title(tr::now, tr::bold),
		tr::lng_telenok_layer_notice_text(
			tr::now,
			TextWithEntities::Simple));
	content->setClickedCallback([] { Telenok::AskSecondLayerAgain(); });
	args.done(content, [content] { content->prepareCollapseSnapshot(); });
}

} // namespace

Spec MakeTelenokSecondLayerSpec() {
	return {
		.priority = Priority::TelenokSecondLayer,
		.available = Available,
		.activate = Activate,
	};
}

} // namespace Dialogs::TopBarSuggestions
