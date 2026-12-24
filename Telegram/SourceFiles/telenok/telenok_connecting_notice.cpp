/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_connecting_notice.h"

#include "base/network_reachability.h"
#include "base/timer.h"
#include "core/application.h"
#include "core/core_settings.h"
#include "main/main_account.h"
#include "main/main_session.h"
#include "mtproto/facade.h"
#include "mtproto/mtp_instance.h"
#include "ui/painter.h"
#include "ui/rp_widget.h"
#include "ui/ui_utility.h"
#include "styles/style_basic.h"

#include <QtGui/QPainterPath>

namespace Telenok {
namespace {

constexpr auto kShowAfter = crl::time(2000);
constexpr auto kShowAtLeast = crl::time(1000);
constexpr auto kIconSize = 36;

} // namespace

rpl::producer<bool> ConnectingNoticeShown(not_null<Main::Session*> session) {
	return [=](auto consumer) {
		auto lifetime = rpl::lifetime();

		struct State {
			std::shared_ptr<base::NetworkReachability> network;
			base::Timer timer;
			crl::time searchingSince = 0;
			crl::time shownSince = 0;
		};
		const auto state = lifetime.make_state<State>();
		state->network = base::NetworkReachability::Instance();

		const auto check = [=] {
			const auto now = crl::now();
			const auto network = state->network->available();
			const auto connected = session->account().mtp().dcstate()
				== MTP::ConnectedState;
			if (connected || !network) {
				state->searchingSince = 0;
			} else if (!state->searchingSince) {
				state->searchingSince = now;
			}
			state->timer.cancel();
			if (!state->shownSince) {
				if (!state->searchingSince) {
					return;
				}
				const auto left = state->searchingSince + kShowAfter - now;
				if (left > 0) {
					state->timer.callOnce(left);
					return;
				}
				state->shownSince = now;
				consumer.put_next(true);
			} else if (!state->searchingSince) {
				const auto left = state->shownSince + kShowAtLeast - now;
				if (network && left > 0) {
					state->timer.callOnce(left);
					return;
				}
				state->shownSince = 0;
				consumer.put_next(false);
			}
		};
		state->timer.setCallback(check);
		consumer.put_next(false);

		// The first one fires for any change of the main connection.
		rpl::merge(
			Core::App().settings().proxy().connectionTypeValue(),
			state->network->availableChanges() | rpl::to_empty
		) | rpl::on_next(check, lifetime);

		return lifetime;
	};
}

not_null<Ui::RpWidget*> CreateConnectingNoticeIcon(
		not_null<Ui::RpWidget*> parent) {
	const auto result = Ui::CreateChild<Ui::RpWidget>(parent);
	const auto size = style::ConvertScale(kIconSize);
	result->resize(size, size);
	result->paintOn([=](QPainter &p) {
		auto hq = PainterHighQualityEnabler(p);
		const auto accent = st::windowBgActive->c;
		auto gradient = QLinearGradient(0, 0, 0, size);
		gradient.setColorAt(0., accent.lighter(115));
		gradient.setColorAt(1., accent);
		p.setPen(Qt::NoPen);
		p.setBrush(gradient);
		p.drawEllipse(0, 0, size, size);

		// One way becomes two.
		p.scale(size / float64(kIconSize), size / float64(kIconSize));
		auto path = QPainterPath(QPointF(18, 26));
		path.lineTo(18, 21);
		path.cubicTo(18, 17, 12.5, 17.5, 12.5, 11.5);
		path.moveTo(18, 21);
		path.cubicTo(18, 17, 23.5, 17.5, 23.5, 11.5);
		for (const auto x : { 12.5, 23.5 }) {
			path.moveTo(x - 3, 14);
			path.lineTo(x, 11);
			path.lineTo(x + 3, 14);
		}
		p.setBrush(Qt::NoBrush);
		p.setPen(QPen(
			st::windowFgActive->c,
			2.,
			Qt::SolidLine,
			Qt::RoundCap,
			Qt::RoundJoin));
		p.drawPath(path);
	});
	return result;
}

} // namespace Telenok
