/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_licenses_box.h"

#include "boxes/abstract_box.h"
#include "lang/lang_keys.h"
#include "settings/settings_common.h"
#include "ui/layers/generic_box.h"
#include "ui/text/text_utilities.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/labels.h"
#include "ui/wrap/vertical_layout.h"

#include "styles/style_layers.h"
#include "styles/style_settings.h"

#include <QtCore/QFile>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>

namespace Telenok {
namespace {

struct Library {
	QString name;
	QString version;
	QString license;
	QString url;
	QStringList texts;
};

[[nodiscard]] std::vector<Library> ReadLibraries() {
	auto file = QFile(u":/misc/telenok_licenses.json"_q);
	if (!file.open(QIODevice::ReadOnly)) {
		LOG(("Telenok Error: Could not read the list of licenses."));
		return {};
	}
	const auto root = QJsonDocument::fromJson(file.readAll()).object();
	const auto texts = root.value(u"texts"_q).toArray();
	const auto items = root.value(u"items"_q).toArray();
	auto result = std::vector<Library>();
	result.reserve(items.size());
	for (const auto &value : items) {
		const auto item = value.toObject();
		auto library = Library{
			.name = item.value(u"name"_q).toString(),
			.version = item.value(u"version"_q).toString(),
			.license = item.value(u"license"_q).toString(),
			.url = item.value(u"url"_q).toString(),
		};
		for (const auto &index : item.value(u"texts"_q).toArray()) {
			library.texts.push_back(texts.at(index.toInt()).toString());
		}
		result.push_back(std::move(library));
	}
	return result;
}

void LibraryBox(not_null<Ui::GenericBox*> box, const Library &library) {
	box->setTitle(rpl::single(library.name));
	box->setWidth(st::boxWideWidth);

	const auto add = [&](TextWithEntities text, int skip = 0) {
		const auto label = box->addRow(object_ptr<Ui::FlatLabel>(
			box,
			rpl::single(std::move(text)),
			st::boxLabel),
			st::boxRowPadding + QMargins(0, skip, 0, 0));
		label->setSelectable(true);
		label->setLinksTrusted();
	};
	if (!library.url.isEmpty()) {
		add(tr::link(library.url, library.url));
	}
	add({ library.version.isEmpty()
		? library.license
		: (library.version + '\n' + library.license) });
	for (const auto &text : library.texts) {
		add({ text.trimmed() }, st::boxMediumSkip);
	}
	box->addButton(tr::lng_close(), [=] { box->closeBox(); });
}

} // namespace

void LicensesBox(not_null<Ui::GenericBox*> box) {
	box->setTitle(tr::lng_telenok_licenses());
	box->setWidth(st::boxWideWidth);

	const auto layout = box->verticalLayout();
	for (auto &library : ReadLibraries()) {
		const auto button = ::Settings::AddButtonWithIcon(
			layout,
			rpl::single(library.name),
			st::settingsButtonNoIcon);
		button->setClickedCallback([=, library = std::move(library)] {
			box->uiShow()->show(Box(LibraryBox, library));
		});
	}
	box->addButton(tr::lng_close(), [=] { box->closeBox(); });
}

void ShowLicensesDemo(const QString &name) {
	Ui::show(Box(LicensesBox));
	for (const auto &library : ReadLibraries()) {
		if (library.name == name) {
			Ui::show(Box(LibraryBox, library), Ui::LayerOption::KeepOther);
			break;
		}
	}
}

} // namespace Telenok
