/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_button.h"

#include "base/timer.h"
#include "data/data_channel.h"
#include "data/data_session.h"
#include "history/history.h"
#include "history/history_item.h"
#include "lang/lang_keys.h"
#include "main/main_session.h"
#include "storage/storage_account.h"
#include "telenok/feed/telenok_feed_link.h"
#include "telenok/feed/telenok_feed_section.h"
#include "ui/painter.h"
#include "ui/widgets/buttons.h"
#include "window/window_session_controller.h"
#include "styles/style_telenok_feed.h"
#include "styles/style_widgets.h"

namespace Telenok::Feed {
namespace {

constexpr auto kCheckDelay = crl::time(15000);
constexpr auto kCheckInterval = crl::time(60 * 1000);
constexpr auto kCheckChannels = 200;
constexpr auto kSeenPref = "telenok_feed_seen_date";

[[nodiscard]] auto &Shown() {
	static auto result = std::map<
		not_null<Window::SessionController*>,
		rpl::variable<bool>>();
	return result;
}

// The date of the newest post among the person's channels, by the chats
// list alone: nothing is asked from anywhere.
[[nodiscard]] TimeId NewestPostDate(not_null<Main::Session*> session) {
	auto result = TimeId();
	for (const auto &channel : FollowedChannels(session, kCheckChannels)) {
		const auto history = session->data().historyLoaded(channel);
		if (const auto last = history ? history->lastMessage() : nullptr) {
			result = std::max(result, last->date());
		}
	}
	return result;
}

} // namespace

void SetFeedShown(
		not_null<Window::SessionController*> controller,
		bool shown) {
	auto &all = Shown();
	const auto i = all.find(controller);
	if (i != end(all)) {
		i->second = shown;
	} else if (shown) {
		all.emplace(controller, rpl::variable<bool>(true));
		controller->lifetime().add([=] {
			Shown().erase(controller);
		});
	}
}

rpl::producer<bool> FeedShownValue(
		not_null<Window::SessionController*> controller) {
	auto &all = Shown();
	auto i = all.find(controller);
	if (i == end(all)) {
		i = all.emplace(controller, rpl::variable<bool>(false)).first;
		controller->lifetime().add([=] {
			Shown().erase(controller);
		});
	}
	return i->second.value();
}

void SetupFeedButton(
		not_null<Ui::RpWidget*> dialogs,
		not_null<Window::SessionController*> controller) {
	const auto button = Ui::CreateChild<Ui::AbstractButton>(dialogs.get());
	const auto size = st::telenokFeedButtonSize;
	const auto shadow = st::telenokFeedButtonShadow;
	button->resize(size + 2 * shadow, size + 2 * shadow);
	button->setAccessibleName(tr::lng_telenok_feed(tr::now));

	struct State {
		bool shown = false;
		bool fresh = false;
		base::Timer timer;
	};
	const auto state = button->lifetime().make_state<State>();
	const auto session = &controller->session();
	const auto check = [=] {
		if (state->shown) {
			return;
		}
		const auto seen = session->local().readPref<QByteArray>(
			kSeenPref).toULongLong();
		const auto fresh = quint64(NewestPostDate(session)) > seen;
		if (state->fresh != fresh) {
			state->fresh = fresh;
			button->update();
		}
	};
	const auto markSeen = [=] {
		session->local().writePref<QByteArray>(
			kSeenPref,
			QByteArray::number(quint64(NewestPostDate(session))));
	};
	state->timer.setCallback(check);
	state->timer.callOnce(kCheckDelay);

	FeedShownValue(
		controller
	) | rpl::on_next([=](bool shown) {
		if (shown || state->shown) {
			markSeen();
		}
		state->shown = shown;
		if (shown) {
			state->fresh = false;
			state->timer.cancel();
		} else {
			state->timer.callEach(kCheckInterval);
		}
		button->update();
	}, button->lifetime());

	button->setClickedCallback([=] {
		if (state->shown) {
			controller->showBackFromStack();
		} else {
			ShowFeed(controller);
		}
	});

	button->paintRequest(
	) | rpl::on_next([=] {
		auto p = QPainter(button);
		PainterHighQualityEnabler hq(p);
		const auto circle = QRect(shadow, shadow, size, size);
		p.setPen(Qt::NoPen);
		p.setBrush(st::historyToDownShadow);
		p.drawEllipse(circle.translated(0, shadow));
		const auto over = button->isOver();
		p.setBrush(state->shown
			? (over ? st::activeButtonBgOver : st::activeButtonBg)
			: (over ? st::historyToDownBgOver : st::historyToDownBg));
		p.drawEllipse(circle);
		const auto &icon = state->shown
			? st::telenokFeedButtonIconActive
			: st::telenokFeedButtonIcon;
		icon.paintInCenter(p, circle);
		if (state->fresh && !state->shown) {
			const auto dot = st::telenokFeedButtonDot;
			const auto shift = st::telenokFeedButtonDotShift;
			p.setBrush(st::activeButtonBg);
			p.drawEllipse(
				circle.x() + circle.width() - dot - shift,
				circle.y() + shift,
				dot,
				dot);
		}
	}, button->lifetime());

	dialogs->sizeValue(
	) | rpl::on_next([=](QSize outer) {
		const auto margin = st::telenokFeedButtonMargin - shadow;
		button->moveToLeft(
			margin,
			outer.height() - margin - button->height());
		button->setVisible(outer.width() >= st::telenokFeedButtonMinColumn);
		button->raise();
	}, button->lifetime());
	button->show();
}

} // namespace Telenok::Feed
