/*
This file is part of Telegram Desktop,
the official desktop application for the Telegram messaging service.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "ui/widgets/fields/masked_input_field.h"
#include "telenok/telenok_phone_entry.h" // Telenok.

namespace Ui {

class CountryCodeInput : public MaskedInputField {
public:
	CountryCodeInput(QWidget *parent, const style::InputField &st);

	void startErasing(QKeyEvent *e);

	[[nodiscard]] rpl::producer<QString> addedToNumber() const {
		return _addedToNumber.events();
	}
	[[nodiscard]] rpl::producer<QString> codeChanged() const {
		return _codeChanged.events();
	}
	[[nodiscard]] rpl::producer<> spacePressed() const {
		return _spacePressed.events();
	}
	// Telenok: what follows the code of a whole number pasted here, all of
	// its digits when no country has such a code.
	[[nodiscard]] rpl::producer<QString> numberPasted() const {
		return _numberPasted.events();
	}

	void codeSelected(const QString &code);

	// Telenok: the country is the person's choice, not the app's guess.
	void setCountryChosen(bool chosen) {
		_countryChosen = chosen;
	}

protected:
	void keyPressEvent(QKeyEvent *e) override;
	void correctValue(
		const QString &was,
		int wasCursor,
		QString &now,
		int &nowCursor) override;

private:
	bool _nosignal = false;
	rpl::event_stream<QString> _addedToNumber;
	rpl::event_stream<QString> _codeChanged;
	rpl::event_stream<> _spacePressed;
	rpl::event_stream<QString> _numberPasted; // Telenok.
	bool _countryChosen = false; // Telenok.
	int _selected = 0; // Telenok: the length before an edit.

};

class PhonePartInput : public MaskedInputField {
public:
	using GroupsCallback = Fn<QVector<int>(const QString &)>;

	PhonePartInput(
		QWidget *parent,
		const style::InputField &st,
		GroupsCallback groupsCallback);

	[[nodiscard]] auto frontBackspaceEvent() const
	-> rpl::producer<not_null<QKeyEvent*>> {
		return _frontBackspaceEvent.events();
	}

	void addedToNumber(const QString &added);
	void chooseCode(const QString &code);

	// Telenok: the sign-in corrects a typed or pasted number.
	void replaceNumber(const QString &digits);
	[[nodiscard]] auto takePasted()
	-> std::optional<Telenok::PhoneEntry::Insertion>;

protected:
	void keyPressEvent(QKeyEvent *e) override;

	void correctValue(
		const QString &was,
		int wasCursor,
		QString &now,
		int &nowCursor) override;
	void paintAdditionalPlaceholder(QPainter &p) override;

private:
	void updatePattern(QVector<int> &&pattern);

	QString _code;
	QString _lastDigits;
	QVector<int> _pattern;
	QString _additionalPlaceholder;
	rpl::event_stream<not_null<QKeyEvent*>> _frontBackspaceEvent;
	GroupsCallback _groupsCallback;
	bool _addingToNumber = false;
	std::optional<Telenok::PhoneEntry::Insertion> _pasted; // Telenok.
	int _selected = 0; // Telenok: the length before an edit.

};

class UsernameInput : public MaskedInputField {
public:
	UsernameInput(
		QWidget *parent,
		const style::InputField &st,
		rpl::producer<QString> placeholder,
		const QString &val,
		const QString &linkPlaceholder);

	void setLinkPlaceholder(const QString &placeholder);
	void setMaxLength(int maxLength);

protected:
	void correctValue(
		const QString &was,
		int wasCursor,
		QString &now,
		int &nowCursor) override;
	void paintAdditionalPlaceholder(QPainter &p) override;

private:
	QString _linkPlaceholder;
	int _maxLength = 0;

};

class PhoneInput : public MaskedInputField {
public:
	using GroupsCallback = Fn<QVector<int>(const QString &)>;

	PhoneInput(
		QWidget *parent,
		const style::InputField &st,
		rpl::producer<QString> placeholder,
		const QString &defaultValue,
		QString value,
		GroupsCallback groupsCallback);

	void clearText();

protected:
	void focusInEvent(QFocusEvent *e) override;

	void correctValue(
		const QString &was,
		int wasCursor,
		QString &now,
		int &nowCursor) override;
	void paintAdditionalPlaceholder(QPainter &p) override;

private:
	QString _defaultValue;
	QVector<int> _pattern;
	QString _additionalPlaceholder;

	GroupsCallback _groupsCallback;

};

} // namespace Ui
