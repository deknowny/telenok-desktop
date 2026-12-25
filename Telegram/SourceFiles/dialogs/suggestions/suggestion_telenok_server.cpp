/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "core/click_handler_types.h"
#include "dialogs/suggestions/suggestion.h"
#include "dialogs/ui/dialogs_top_bar_suggestion_content.h"
#include "lang/lang_keys.h"
#include "main/main_session.h"
#include "telenok/telenok_server_notices.h"
#include "ui/text/text_utilities.h"
#include "window/window_session_controller.h"

namespace Dialogs::TopBarSuggestions {
namespace {

bool Available(const Context &context) {
	return !context.session->frozen()
		&& context.telenokNotices->current().has_value();
}

void Activate(ActivateArgs args) {
	const auto notices = args.context.telenokNotices;
	const auto content = args.context.ensureContent();
	const auto findController = args.context.findController;
	const auto fill = [=](const Telenok::ServerNotice &notice) {
		using RightIcon = TopBarSuggestionContent::RightIcon;
		content->setRightIcon(notice.dismissible
			? RightIcon::Close
			: RightIcon::None);
		if (notice.dismissible) {
			content->setHideCallback([=] { notices->dismiss(notice); });
		}
		content->setLeadingWidget(
			Telenok::CreateServerNoticeIcon(content, notice));
		content->setClickedCallback([=] {
			notices->tapped(notice);
			UrlClickHandler::Open(
				notice.url,
				QVariant::fromValue(ClickHandlerContext{
					.sessionWindow = base::make_weak(findController()),
				}));
		});

		// The button is words under the text, as on phones: a press
		// anywhere on the card does the same.
		const auto language = Lang::Id();
		const auto &copy = notice.copy(language);
		const auto &button = notice.button(language);
		auto text = TextWithEntities{ copy.text };
		if (!button.isEmpty()) {
			text.append('\n').append(Ui::Text::Colorized(button));
		}
		content->setContent(tr::bold(copy.title), std::move(text));
		notices->shown(notice);
	};

	// Another notice may take the place of this one. When there is none the
	// list itself closes the card.
	rpl::merge(
		notices->changes(),
		Lang::Updated()
	) | rpl::on_next([=] {
		if (const auto &notice = notices->current()) {
			fill(base::duplicate(*notice));
		}
	}, *args.lifetime);

	if (const auto &notice = notices->current()) {
		fill(base::duplicate(*notice));
		args.done(content, [content] { content->prepareCollapseSnapshot(); });
	}
}

} // namespace

Spec MakeTelenokServerSpec() {
	return {
		.priority = Priority::TelenokServer,
		.available = Available,
		.activate = Activate,
	};
}

} // namespace Dialogs::TopBarSuggestions
