/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

namespace Ui {
class GenericBox;
} // namespace Ui

namespace Telenok {

// Settings -> Licenses: the third-party libraries inside the app, their
// authors and the full license texts. The list is a resource made by
// telenok/licenses/generate.py of the garvis repository, not by hand.
void LicensesBox(not_null<Ui::GenericBox*> box);

// For the CI screenshots: the list, and the texts of one library over it.
void ShowLicensesDemo(const QString &name);

} // namespace Telenok
