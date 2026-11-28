/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_brand_strings.h"

namespace Telenok {
namespace {

struct Entry {
	const char *key;
	const char *russian;
};

// Keep in sync with the English values in Resources/langs/lang.strings.
// Placeholders ({version}, {link}, ...) must match the English ones,
// otherwise the language parser rejects the value.
constexpr Entry kEntries[] = {
	{ "lng_open_from_tray", "Открыть Телёнок" },
	{ "lng_quit_from_tray", "Закрыть Телёнок" },
	{ "lng_tray_icon_text", "Телёнок продолжает работать здесь,\nэто можно изменить в Настройках.\nЕсли значок пропадёт из трея,\nего можно вернуть из скрытых значков." },
	{ "lng_error_start_minimized_passcoded", "У вас установлен код-пароль, поэтому Телёнок нельзя запустить свёрнутым: сначала он попросит ввести код-пароль." },
	{ "lng_proxy_unsupported", "Ваша версия Телёнка не поддерживает этот тип прокси или ссылка на прокси неверна. Обновите Телёнок до последней версии." },
	{ "lng_intro_about", "Добро пожаловать в Телёнок — приложение для ваших чатов Telegram.\nБыстрое и безопасное." },
	{ "lng_update_telegram", "Обновить Телёнок" },
	{ "lng_sure_save_language", "Телёнок перезапустится, чтобы сменить язык" },
	{ "lng_settings_auto_start_disabled_uwp", "Запуск вместе с системой отключён в настройках Windows.\n\nВключите Телёнок в разделе «Автозагрузка»." },
	{ "lng_passcode_about", "Когда установлен код-пароль, над списком чатов появляется значок замка. Нажмите на него, чтобы заблокировать Телёнок.\n\nВнимание: если вы забудете код-пароль, придётся выйти из Телёнка и войти снова." },
	{ "lng_passcode_about2", "Нажмите на него, чтобы заблокировать Телёнок." },
	{ "lng_passcode_about3", "Внимание: если вы забудете код-пароль, придётся выйти из Телёнка и войти снова." },
	{ "lng_proxy_web_fallback", "Встроенный веб-транспорт не смог подключиться. Телёнок продолжит попытки в фоне. Можно открыть страницу прокси в браузере." },
	{ "lng_logout_set_passcode_about", "Защитите Телёнок код-паролем, чтобы другие не могли его открыть." },
	{ "lng_settings_passkeys_unsigned_error", "Ключи входа недоступны в этой сборке Телёнка." },
	{ "lng_bot_share_location_unavailable", "К сожалению, отправка геопозиции пока недоступна в Телёнке." },
	{ "lng_unsupported_message_text", "Обновите Телёнок, чтобы увидеть это сообщение" },
	{ "lng_unsupported_block_text", "Обновите Телёнок, чтобы увидеть эту часть сообщения" },
	{ "lng_open_link_unsupported", "Телёнок не может открыть эту ссылку." },
	{ "lng_about_text1", "Неофициальное бесплатное приложение для Telegram на {api_link}.\nНе связано с Telegram." },
	{ "lng_new_version_wrap", "Телёнок обновлён до версии {version}\n\n{changes}\n\nПолная история версий:\n{link}" },
	{ "lng_group_call_mac_access", "У Телёнка нет доступа к вводу с клавиатуры во всей системе, он нужен для режима «Нажми и говори»." },
	{ "lng_group_call_mac_screencast_access", "У Телёнка нет доступа к записи экрана, он нужен для демонстрации экрана." },
	{ "lng_terms_delete_warning", "Внимание: это безвозвратно удалит ваш аккаунт Telegram и все данные, которые хранятся в облаке Telegram.\n\nВажно: можно нажать «Отмена» и сначала выгрузить данные. (Для этого откройте последнюю версию Телёнка и перейдите в Настройки > Продвинутые настройки > Экспорт данных из Telegram.)" },
	{ "lng_passport_app_out_of_date", "Ваша версия Телёнка устарела и не может обработать этот запрос. Обновите Телёнок." },
	{ "lng_outdated_soon", "Иначе Телёнок перестанет обновляться {date}." },
	{ "lng_outdated_now", "Чтобы Телёнок мог обновляться до новых версий." },
	{ "lng_screen_reader_bar_text", "Телёнок работает в режиме экранного диктора." },
	{ "lng_wallet_protection_open_warning_lock", "Любой, кто получит доступ к разблокированному Телёнку на этом компьютере, сможет украсть средства вашего кошелька.\n\nЭто можно изменить позже в разделе «Код-пароль» меню кошелька." },
};

[[nodiscard]] bool IsRussian(const QString &languageId) {
	return languageId == u"ru"_q || languageId.startsWith(u"ru-"_q);
}

} // namespace

BrandValue BrandOverride(
		const QByteArray &key,
		const QString &languageId,
		QByteArray *replacement) {
	for (const auto &entry : kEntries) {
		if (key == QByteArray(entry.key)) {
			if (!IsRussian(languageId)) {
				return BrandValue::Keep;
			}
			*replacement = QByteArray(entry.russian);
			return BrandValue::Replace;
		}
	}
	return BrandValue::NotBrand;
}

} // namespace Telenok
