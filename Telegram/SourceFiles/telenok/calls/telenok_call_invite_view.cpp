/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/calls/telenok_call_invite_view.h"

#include "lang/lang_keys.h"
#include "telenok/calls/telenok_call_invite_rules.h"
#include "ui/image/image_prepare.h"
#include "ui/layers/generic_box.h"
#include "ui/layers/show.h"
#include "ui/painter.h"
#include "ui/toast/toast.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/labels.h"
#include "ui/wrap/vertical_layout.h"
#include "window/main_window.h"
#include "styles/style_calls.h"
#include "styles/style_layers.h"
#include "styles/style_telenok_call_invite.h"

#include <QtCore/QCoreApplication>
#include <QtNetwork/QNetworkAccessManager>
#include <QtNetwork/QNetworkReply>
#include <QtNetwork/QNetworkRequest>

namespace Telenok::Calls {
namespace {

constexpr auto kImageMaxBytes = 1'000'000;
constexpr auto kImageTimeoutMs = 6000;

// The rule's picture, whose address the rules have checked: no redirects.
void LoadImage(
		const QString &url,
		not_null<QWidget*> context,
		Fn<void(QImage)> done) {
	static const auto Network = new QNetworkAccessManager(
		QCoreApplication::instance());
	auto request = QNetworkRequest(QUrl(url));
	request.setTransferTimeout(kImageTimeoutMs);
	request.setAttribute(
		QNetworkRequest::RedirectPolicyAttribute,
		QNetworkRequest::ManualRedirectPolicy);
	const auto reply = Network->get(request);
	QObject::connect(
		reply,
		&QNetworkReply::downloadProgress,
		reply,
		[=](qint64 received, qint64 total) {
			if (received > kImageMaxBytes || total > kImageMaxBytes) {
				reply->abort();
			}
		});
	QObject::connect(
		reply,
		&QNetworkReply::finished,
		reply,
		&QObject::deleteLater);
	QObject::connect(reply, &QNetworkReply::finished, context.get(), [=] {
		const auto status = reply->attribute(
			QNetworkRequest::HttpStatusCodeAttribute).toInt();
		const auto type = reply->header(
			QNetworkRequest::ContentTypeHeader
		).toString().section(QChar(';'), 0, 0).trimmed();
		if (reply->error() != QNetworkReply::NoError
			|| status != 200
			|| (type != u"image/png"_q
				&& type != u"image/jpeg"_q
				&& type != u"image/webp"_q)) {
			return;
		}
		auto image = Images::Read({ .content = reply->readAll() }).image;
		if (!image.isNull()) {
			done(std::move(image));
		}
	});
}

[[nodiscard]] object_ptr<Ui::RpWidget> MakePicture(
		QWidget *parent,
		const InviteRule &rule,
		int size) {
	auto result = object_ptr<Ui::RpWidget>(parent);
	const auto raw = result.data();
	raw->resize(size, size);
	raw->setNaturalWidth(size);
	raw->setAttribute(Qt::WA_TransparentForMouseEvents);

	const auto image = raw->lifetime().make_state<QImage>();
	const auto set = [=](const QImage &loaded) {
		const auto ratio = style::DevicePixelRatio();
		*image = loaded.scaled(
			QSize(size, size) * ratio,
			Qt::KeepAspectRatio,
			Qt::SmoothTransformation);
		image->setDevicePixelRatio(ratio);
		raw->update();
	};
	const auto illustration = rule.illustration;
	if (illustration == InviteIllustration::Telenok) {
		set(Window::LogoNoMargin());
	}
	if (!rule.image.isEmpty()) {
		LoadImage(rule.image, raw, set);
	}
	raw->paintRequest() | rpl::on_next([=] {
		auto p = QPainter(raw);
		if (!image->isNull()) {
			const auto shown = image->size() / image->devicePixelRatio();
			p.drawImage(
				(size - shown.width()) / 2,
				(size - shown.height()) / 2,
				*image);
			return;
		}
		auto hq = PainterHighQualityEnabler(p);
		p.setPen(Qt::NoPen);
		p.setBrush(st::activeButtonBg);
		p.drawEllipse(raw->rect());
		const auto &icon = (illustration == InviteIllustration::Phone)
			? st::telenokInviteIconPhone
			: st::telenokInviteIconMessage;
		icon.paintInCenter(p, raw->rect());
	}, raw->lifetime());
	return result;
}

void AddButton(
		not_null<Ui::VerticalLayout*> container,
		const InviteRule::Button &button,
		const style::RoundButton &st,
		const style::margins &margin,
		Fn<void(InviteAction)> pressed) {
	const auto line = container->add(
		object_ptr<Ui::RpWidget>(container),
		margin);
	const auto raw = Ui::CreateChild<Ui::RoundButton>(
		line,
		rpl::single(button.title),
		st);
	raw->setTextTransform(Ui::RoundButtonTextTransform::NoTransform);
	line->resize(line->width(), raw->height());
	line->widthValue() | rpl::on_next([=](int width) {
		if (width > 0) {
			raw->setFullWidth(width);
			raw->moveToLeft(0, 0, width);
		}
	}, raw->lifetime());
	raw->setClickedCallback([=, action = button.action] {
		pressed(action);
	});
}

[[nodiscard]] bool HasClose(const std::vector<InviteRule::Button> &buttons) {
	return ranges::contains(
		buttons,
		InviteAction::Close,
		&InviteRule::Button::action);
}

void FillSheet(
		not_null<Ui::GenericBox*> box,
		const InviteRule &rule,
		bool dark,
		Fn<void(InviteAction)> pressed) {
	box->setStyle(dark ? st::telenokInviteSheetDark : st::telenokInviteSheet);
	box->setNoContentMargin(true);
	box->setWidth(st::boxWideWidth);
	if (!HasClose(rule.buttons)) {
		box->addTopButton(st::boxTitleClose, [=] {
			pressed(InviteAction::Close);
		});
	}
	const auto label = [&](
			const QString &text,
			const style::FlatLabel &st,
			const style::margins &margin) {
		const auto raw = box->addRow(
			object_ptr<Ui::FlatLabel>(box, text, st),
			margin,
			style::al_top);
		if (dark) {
			raw->setTextColorOverride(st::groupCallMembersFg->c);
		}
	};
	box->addRow(
		MakePicture(box, rule, st::telenokInviteSheetPicture),
		st::telenokInviteSheetPictureMargin,
		style::al_top);
	label(
		rule.title,
		st::telenokInviteSheetTitle,
		st::telenokInviteSheetTitleMargin);
	label(
		rule.text,
		st::telenokInviteSheetText,
		st::telenokInviteSheetTextMargin);
	auto first = true;
	for (const auto &button : rule.buttons) {
		const auto primary = first && (button.action != InviteAction::Close);
		AddButton(
			box->verticalLayout(),
			button,
			(primary
				? st::telenokInviteSheetButton
				: st::telenokInviteSheetSecondary),
			st::telenokInviteSheetButtonMargin,
			pressed);
		first = false;
	}
	box->addSkip(st::telenokInviteSheetBottom);
}

[[nodiscard]] object_ptr<Ui::RpWidget> MakeBanner(
		const InviteRule &rule,
		Fn<void(InviteAction)> pressed) {
	auto result = object_ptr<Ui::VerticalLayout>((QWidget*)nullptr);
	const auto raw = result.data();
	raw->add(object_ptr<Ui::FlatLabel>(
		raw,
		rule.title,
		st::telenokInviteBannerTitle));
	raw->add(
		object_ptr<Ui::FlatLabel>(
			raw,
			rule.text,
			st::telenokInviteBannerText),
		st::telenokInviteBannerTextMargin);
	const auto &st = st::telenokInviteBannerButton;
	for (const auto &button : rule.buttons) {
		AddButton(raw, button, st, {}, pressed);
	}
	if (!HasClose(rule.buttons)) {
		AddButton(
			raw,
			{ tr::lng_close(tr::now), InviteAction::Close },
			st,
			{},
			pressed);
	}
	raw->resizeToWidth(st::telenokInviteBannerWidth);
	raw->setNaturalWidth(st::telenokInviteBannerWidth);
	return result;
}

} // namespace

Fn<void()> ShowInviteCard(const InviteRule &full, InviteCardArgs &&args) {
	auto rule = full;
	if (!args.canSend) {
		rule.buttons.erase(
			ranges::remove(
				rule.buttons,
				InviteAction::Send,
				&InviteRule::Button::action),
			end(rule.buttons));
	}
	if (rule.surface == InviteSurface::None
		|| rule.buttons.empty()
		|| !args.show
		|| !args.show->valid()) {
		return nullptr;
	}
	struct State {
		Fn<void()> remove;
		bool over = false;
	};
	const auto state = std::make_shared<State>();
	const auto hide = [=] {
		state->over = true;
		if (const auto remove = base::take(state->remove)) {
			remove();
		}
	};
	const auto pressed = [=, tapped = args.tapped](InviteAction action) {
		// A quick second press comes while the card still fades.
		if (!state->over) {
			const auto callback = tapped;
			hide();
			callback(action);
		}
	};
	if (rule.surface == InviteSurface::Banner) {
		const auto toast = args.show->showToast({
			.content = MakeBanner(rule, pressed),
			.iconContent = MakePicture(
				nullptr,
				rule,
				st::telenokInviteBannerPicture),
			.attach = RectPart::Top,
			.acceptinput = true,
			.infinite = true,
		});
		state->remove = [=] {
			if (const auto strong = toast.get()) {
				strong->hideAnimated();
			}
		};
	} else {
		const auto box = args.show->show(
			Box(
				FillSheet,
				rule,
				args.overCall,
				Fn<void(InviteAction)>(pressed)));
		state->remove = [=] {
			if (const auto strong = box.get()) {
				strong->closeBox();
			}
		};
	}
	return hide;
}

} // namespace Telenok::Calls
