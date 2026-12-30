/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_second_layer.h"

#include "base/timer.h"
#include "base/weak_qptr.h"
#include "core/application.h"
#include "info/profile/info_profile_icon.h"
#include "lang/lang_keys.h"
#include "lottie/lottie_icon.h"
#include "main/main_account.h"
#include "mtproto/facade.h"
#include "mtproto/mtp_instance.h"
#include "settings/settings_common.h"
#include "telenok/net/telenok_local_router.h"
#include "telenok/telenok_second_layer_rules.h"
#include "ui/controls/feature_list.h"
#include "ui/layers/generic_box.h"
#include "ui/text/text_utilities.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/labels.h"
#include "ui/wrap/slide_wrap.h"
#include "ui/wrap/vertical_layout.h"
#include "window/window_controller.h"
#include "styles/style_boxes.h"
#include "styles/style_chat.h"
#include "styles/style_info.h"
#include "styles/style_layers.h"
#include "styles/style_menu_icons.h"
#include "styles/style_telenok_tab_bar.h"

namespace Telenok {
namespace {

constexpr auto kCheckInterval = crl::time(300);
constexpr auto kAnswerTimeout = 3 * crl::time(1000);

// Telegram is asked at 0, 2, 6, 14, 22, 30... seconds of a connection, and
// the three last questions wait: an answer may take up to 24 seconds.
constexpr auto kAskAgainTimeout = 2 * crl::time(1000);
constexpr auto kAskAgainLongest = 8 * crl::time(1000);
constexpr auto kAskedAtOnce = 3;

enum class Stage {
	Asks,
	Connects,
	TriesLonger,
	Failed,
};

struct SecondLayer {
	SecondLayerRules rules;
	rpl::variable<Stage> stage = Stage::Asks;
	base::weak_qptr<Ui::BoxContent> box;
	base::Timer timer;
	base::Timer calmTimer;
	rpl::variable<bool> calm = true;
	bool shown = false;
	bool closesByItself = false;
	int generation = 0;

	// Whether Telegram answered through the connection there is now.
	const void *askedOf = nullptr; // Only compared.
	MTP::DcId askedDc = 0;
	int askGeneration = 0;
	std::vector<mtpRequestId> asked;
	crl::time connectedAt = 0;
	crl::time askedAt = 0;
	crl::time askAgainIn = kAskAgainTimeout;
	bool asking = false;
	bool answered = false;

	rpl::lifetime lifetime;
};

std::unique_ptr<SecondLayer> Instance;

void AboutBox(not_null<Ui::GenericBox*> box) {
	box->setWidth(st::boxWideWidth);
	box->setStyle(st::stakeBox);
	box->setTitle(tr::lng_telenok_layer_about_title());
	box->addTopButton(st::boxTitleClose, [=] { box->closeBox(); });

	const auto add = [&](
			const style::icon &icon,
			const QString &title,
			const QString &text) {
		box->addRow(Ui::MakeFeatureListEntry(box, {
			icon,
			title,
			TextWithEntities{ text },
		}));
	};
	add(
		st::menuIconLock,
		tr::lng_telenok_layer_about_what(tr::now),
		tr::lng_telenok_layer_about_what_text(tr::now));
	add(
		st::menuIconInfo,
		tr::lng_telenok_layer_about_mtproxy(tr::now),
		tr::lng_telenok_layer_about_mtproxy_text(tr::now));
	add(
		st::menuIconLink,
		tr::lng_telenok_layer_about_servers(tr::now),
		tr::lng_telenok_layer_about_servers_text(tr::now));
	add(
		st::menuIconStealth,
		tr::lng_telenok_layer_about_sees(tr::now),
		tr::lng_telenok_layer_about_sees_text(tr::now));
	add(
		st::menuIconSettings,
		tr::lng_telenok_layer_about_off(tr::now),
		tr::lng_telenok_layer_about_off_text(tr::now));

	box->addButton(tr::lng_telenok_layer_understood(), [=] {
		box->closeBox();
	});
}

void AddParagraph(
		not_null<Ui::GenericBox*> box,
		const style::icon &icon,
		TextWithEntities text,
		const style::FlatLabel &st,
		Fn<void()> link = nullptr) {
	const auto row = box->addRow(
		object_ptr<Ui::RpWidget>(box),
		st::boxRowPadding + st::telenokLayerParagraphMargin);
	Ui::CreateChild<Info::Profile::FloatingIcon>(
		row,
		icon,
		st::telenokLayerIconPosition)->show();
	const auto label = Ui::CreateChild<Ui::FlatLabel>(
		row,
		rpl::single(std::move(text)),
		st);
	label->show();
	if (link) {
		label->setClickHandlerFilter([=](const auto &...) {
			link();
			return false;
		});
	}
	row->widthValue() | rpl::on_next([=](int width) {
		const auto left = st::infoStarsFeatureLabelLeft;
		label->resizeToWidth(width - left);
		label->moveToLeft(left, 0, width);
		row->resize(width, label->height());
	}, row->lifetime());
}

void AskBox(
		not_null<Ui::GenericBox*> box,
		rpl::producer<Stage> stage,
		Fn<void()> agree) {
	box->setWidth(st::boxWideWidth);
	box->setStyle(st::stakeBox);
	box->setNoContentMargin(true);
	box->addTopButton(st::boxTitleClose, [=] { box->closeBox(); });

	const auto size = st::telenokLayerLottieSize;
	auto lottie = Settings::CreateLottieIcon(
		box->verticalLayout(),
		{ .name = u"cloud_password/intro"_q, .sizeOverride = { size, size } },
		st::telenokLayerLottiePadding);
	const auto animate = std::move(lottie.animate);
	box->addRow(std::move(lottie.widget), style::al_top);
	box->showFinishes() | rpl::take(1) | rpl::on_next([=] {
		animate(anim::repeat::once);
	}, box->lifetime());

	box->addRow(
		object_ptr<Ui::FlatLabel>(
			box,
			tr::lng_telenok_layer_title(),
			st::telenokLayerTitle),
		st::boxRowPadding + st::telenokLayerTitleMargin,
		style::al_top);

	AddParagraph(
		box,
		st::telenokLayerIconLock,
		tr::lng_telenok_layer_text(
			tr::now,
			lt_link,
			tr::link(tr::lng_telenok_layer_text_link(tr::now)),
			tr::marked),
		st::telenokLayerText,
		[=] { box->getDelegate()->show(Box(AboutBox)); });
	AddParagraph(
		box,
		st::telenokLayerIconLink,
		{ tr::lng_telenok_layer_servers(tr::now) },
		st::telenokLayerServers);

	const auto trying = box->addRow(
		object_ptr<Ui::SlideWrap<Ui::FlatLabel>>(
			box,
			object_ptr<Ui::FlatLabel>(
				box,
				rpl::duplicate(stage) | rpl::map([](Stage stage) {
					return (stage == Stage::Failed)
						? tr::lng_telenok_layer_failed()
						: tr::lng_telenok_layer_slow();
				}) | rpl::flatten_latest(),
				st::telenokLayerTrying),
			st::telenokLayerParagraphMargin),
		style::al_top);
	trying->toggleOn(
		rpl::duplicate(stage) | rpl::map(
			rpl::mappers::_1 == Stage::TriesLonger
				|| rpl::mappers::_1 == Stage::Failed));
	trying->finishAnimating();

	const auto button = box->addButton(rpl::duplicate(
		stage
	) | rpl::map([](Stage stage) {
		switch (stage) {
		case Stage::Asks: return tr::lng_telenok_layer_agree();
		case Stage::Connects:
		case Stage::TriesLonger: return tr::lng_telenok_layer_connecting();
		case Stage::Failed: return tr::lng_telenok_layer_again();
		}
		Unexpected("Stage in Telenok::AskBox.");
	}) | rpl::flatten_latest(), agree);
	std::move(stage) | rpl::on_next([=](Stage stage) {
		button->setAttribute(
			Qt::WA_TransparentForMouseEvents,
			(stage == Stage::Connects || stage == Stage::TriesLonger));
	}, button->lifetime());
}

// Not the state alone: it says «connected» on the first packet back, and
// some networks let through nothing after that one.
[[nodiscard]] bool Answers(not_null<Main::Account*> account) {
	const auto raw = Instance.get();
	auto &mtp = account->mtp();
	const auto dc = mtp.mainDcId();
	const auto cancelAsked = [&](int left) {
		while (int(raw->asked.size()) > left) {
			mtp.cancel(raw->asked.front());
			raw->asked.erase(raw->asked.begin());
		}
	};
	if (raw->askedOf != &mtp || raw->askedDc != dc) {
		if (raw->askedOf != &mtp) {
			raw->asked.clear(); // They went away with their instance.
		}
		cancelAsked(0);
		raw->askedOf = &mtp;
		raw->askedDc = dc;
		++raw->askGeneration;
		raw->connectedAt = 0;
		raw->asking = raw->answered = false;
	}
	if (mtp.dcstate() != MTP::ConnectedState) {
		raw->connectedAt = 0;
		raw->answered = false;
		return false;
	}
	if (!raw->connectedAt) {
		raw->connectedAt = crl::now();
		raw->askAgainIn = kAskAgainTimeout;
	}
	const auto now = crl::now();
	if (raw->asking && (now - raw->askedAt >= raw->askAgainIn)) {
		// The request may be gone with the connection it was sent through. A
		// late answer to it is taken all the same: some networks need longer.
		raw->asking = false;
		raw->askAgainIn = std::min(2 * raw->askAgainIn, kAskAgainLongest);
	}
	if (raw->answered) {
		cancelAsked(0);
		return true;
	} else if (raw->asking) {
		return false;
	}
	// Unsent ones would wait in the queue and go all at once some day.
	cancelAsked(kAskedAtOnce - 1);
	raw->asking = true;
	raw->askedAt = now;
	const auto generation = raw->askGeneration;
	const auto finish = [=](bool answered) {
		if (Instance && Instance->askGeneration == generation) {
			Instance->asking = false;
			Instance->answered |= answered;
		}
	};
	raw->asked.push_back(mtp.send(MTPhelp_GetNearestDc(), [=](const MTP::Response &) {
		finish(true);
		return true;
	}, [=](const MTP::Error &error, const MTP::Response &) {
		if (MTP::IsDefaultHandledError(error)) {
			return false; // Sent again by itself.
		}
		finish(error.code() >= 300 && error.code() < 500);
		return true;
	}));
	return false;
}

void Agree() {
	const auto raw = Instance.get();
	if (!raw
		|| raw->stage.current() == Stage::Connects
		|| raw->stage.current() == Stage::TriesLonger) {
		return;
	}
	raw->rules.agreed(crl::now());
	raw->answered = false;
	raw->stage = Stage::Connects;
	// Once more: mthell never stops looking, a new start would only throw
	// away what it has found.
	if (!Net::OtherRoutesAllowed()) {
		Net::SetOtherRoutesAllowed(true);
	}
}

void Show(not_null<Window::Controller*> window) {
	const auto raw = Instance.get();
	const auto generation = ++raw->generation;
	raw->stage = Stage::Asks;
	raw->closesByItself = false;
	raw->shown = true;
	auto box = Box(AskBox, raw->stage.value(), Fn<void()>(Agree));
	// Also when the window goes away with the box, or something replaces it.
	QObject::connect(box.data(), &QObject::destroyed, [=] {
		if (!Instance || Instance->generation != generation) {
			return;
		}
		Instance->shown = false;
	});
	box->boxClosing() | rpl::on_next([=] {
		if (!Instance || Instance->generation != generation) {
			return;
		}
		Instance->shown = false;
		if (!Instance->closesByItself && !Instance->rules.waits()) {
			Instance->rules.closedByPerson();
		}
	}, box->lifetime());
	raw->box = window->show(std::move(box));
	LOG(("Telenok: the second layer is asked for."));
}

void Close() {
	Instance->closesByItself = true;
	if (const auto strong = Instance->box.get()) {
		strong->closeBox();
	}
	Instance->shown = false;
}

void Check() {
	const auto raw = Instance.get();
	const auto window = Core::App().activePrimaryWindow();
	const auto locked = !window || Core::App().passcodeLocked();
	const auto connected = window && Answers(&window->account());
	const auto asking = window
		&& !connected
		&& raw->connectedAt
		&& (crl::now() - raw->connectedAt < kAnswerTimeout);
	using Action = SecondLayerRules::Action;
	switch (raw->rules.check(crl::now(), {
		.needed = Net::OtherRoutesNeeded(),
		.connected = connected,
		.asking = asking,
		.window = !locked,
		.calm = raw->calm.current(),
		.login = window && !window->sessionController(),
		.shown = raw->shown,
	})) {
	case Action::None: break;
	case Action::Show: Show(window); break;
	case Action::Close: Close(); break;
	case Action::SayLonger: raw->stage = Stage::TriesLonger; break;
	case Action::SayFailed: raw->stage = Stage::Failed; break;
	case Action::CloseTrying:
		Close();
		if (window) {
			window->showToast(tr::lng_telenok_layer_slow(tr::now));
		}
		break;
	}
	if (!raw->shown && !Net::OtherRoutesNeeded()) {
		raw->timer.cancel();
		raw->connectedAt = 0;
		raw->answered = false;
	}
}

} // namespace

void StartSecondLayer() {
	if (Instance || !Net::HasLocalRouter()) {
		return;
	}
	Instance = std::make_unique<SecondLayer>();
	Instance->timer.setCallback(Check);
	Instance->calmTimer.setCallback([] { Instance->calm = false; });
	Instance->calmTimer.callOnce(SecondLayerRules::kCalm);
	Net::OtherRoutesNeededValue(
	) | rpl::filter(
		rpl::mappers::_1
	) | rpl::on_next([] {
		Instance->timer.callEach(kCheckInterval);
	}, Instance->lifetime);
}

void FinishSecondLayer() {
	Instance = nullptr;
}

bool SecondLayerNoticeNeeded() {
	return Instance
		&& !Instance->calm.current()
		&& Net::OtherRoutesNeeded();
}

rpl::producer<bool> SecondLayerNoticeNeededValue() {
	return Instance
		? rpl::combine(
			Instance->calm.value(),
			Net::OtherRoutesNeededValue(),
			!rpl::mappers::_1 && rpl::mappers::_2
		) | rpl::distinct_until_changed() | rpl::type_erased
		: (rpl::single(false) | rpl::type_erased);
}

void AskSecondLayerAgain() {
	if (Instance) {
		Instance->rules.askedAgain();
	}
}

} // namespace Telenok
