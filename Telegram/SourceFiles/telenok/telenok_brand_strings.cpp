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
	{ "lng_telenok_calls_relay", "Звонки через ретранслятор" },
	{ "lng_telenok_calls_relay_auto", "Авто" },
	{ "lng_telenok_calls_relay_always", "Всегда" },
	{ "lng_telenok_calls_relay_never", "Никогда" },
	{ "lng_telenok_calls_relay_about", "«Авто»: звонок идёт через ретранслятор Телёнка, а если он недоступен — напрямую. «Всегда»: только через ретранслятор. Звонок зашифрован от устройства до устройства." },
	{ "lng_telenok_calls_relay_unavailable", "Не удалось подключиться через ретранслятор." },
	{ "lng_telenok_connecting_title", "Телёнок бодается" },
	{ "lng_telenok_connecting_about", "Перебираем варианты и пытаемся подключиться" },
	{ "lng_open_from_tray", "Открыть Телёнок" },
	{ "lng_quit_from_tray", "Закрыть Телёнок" },
	{ "lng_mac_menu_about_telegram", "О программе {telegram}" },
	{ "lng_tray_icon_text", "Телёнок продолжает работать здесь,\nэто можно изменить в Настройках.\nЕсли значок пропадёт из трея,\nего можно вернуть из скрытых значков." },
	{ "lng_error_start_minimized_passcoded", "У вас установлен код-пароль, поэтому Телёнок нельзя запустить свёрнутым: сначала он попросит ввести код-пароль." },
	{ "lng_proxy_unsupported", "Ваша версия Телёнка не поддерживает этот тип прокси или ссылка на прокси неверна. Обновите Телёнок до последней версии." },
	{ "lng_intro_about", "Добро пожаловать в Телёнок — приложение для ваших чатов Telegram." },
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
	{ "lng_unsupported_message_text", "Ваша версия Телёнка не умеет показывать это сообщение" },
	{ "lng_unsupported_block_text", "Обновите Телёнок, чтобы увидеть эту часть сообщения" },
	{ "lng_open_link_unsupported", "Телёнок не может открыть эту ссылку." },
	{ "lng_about_text1", "Неофициальное бесплатное приложение для Telegram на {api_link}.\nНе связано с Telegram." },
	{ "lng_new_version_wrap", "Телёнок обновлён до версии {version}\n\n{changes}\n\nПолная история версий:\n{link}" },
	{ "lng_group_call_mac_access", "У Телёнка нет доступа к вводу с клавиатуры во всей системе, он нужен для режима «Нажми и говори»." },
	{ "lng_group_call_mac_screencast_access", "У Телёнка нет доступа к записи экрана, он нужен для демонстрации экрана." },
	{ "lng_terms_delete_warning", "Аккаунт Telegram будет удалён безвозвратно вместе со всем, что хранится на серверах Telegram. Если данные нужны, нажмите «Отмена» и сначала сохраните их: в настройках Телёнка есть «Экспорт данных из Telegram»." },
	{ "lng_passport_app_out_of_date", "Ваша версия Телёнка устарела и не может обработать этот запрос. Обновите Телёнок." },
	{ "lng_outdated_soon", "Иначе Телёнок перестанет обновляться {date}." },
	{ "lng_outdated_now", "Чтобы Телёнок мог обновляться до новых версий." },
	{ "lng_screen_reader_bar_text", "Телёнок работает в режиме экранного диктора." },
	{ "lng_screen_reader_bar_disable", "Отключить" },
	{ "lng_screen_reader_confirm_disable", "Отключить" },
	{ "lng_screen_reader_settings_title", "Экранный диктор" },
	{ "lng_screen_reader_settings_disable", "Отключить режим экранного диктора" },
	{ "lng_wallet_protection_open_warning_lock", "Любой, кто получит доступ к разблокированному Телёнку на этом компьютере, сможет украсть средства вашего кошелька.\n\nЭто можно изменить позже в разделе «Код-пароль» меню кошелька." },
	{ "lng_bad_photo", "К сожалению, Телёнок не может обработать изображение этого типа." },
	{ "lng_bad_video", "К сожалению, Телёнок не может обработать видео этого типа." },
	{ "lng_settings_auto_start", "Запускать Телёнок при старте системы" },
	{ "lng_settings_add_sendto", "Добавить Телёнок в меню «Отправить»" },
	{ "lng_settings_passcode_lock_app", "Блокировать Телёнок код-паролем" },
	{ "lng_settings_use_winhello_about", "Чтобы разблокировать Телёнок через Windows Hello, сначала один раз введите код-пароль." },
	{ "lng_settings_use_touchid_about", "Чтобы разблокировать Телёнок через Touch ID, сначала один раз введите код-пароль." },
	{ "lng_settings_use_applewatch_about", "Чтобы разблокировать Телёнок через Apple Watch, сначала один раз введите код-пароль." },
	{ "lng_settings_use_systempwd_about", "Чтобы разблокировать Телёнок системным паролем, сначала один раз введите код-пароль." },
	{ "lng_theme_no_desktop", "К сожалению, в этой теме нет версии для компьютера." },
	{ "lng_download_path_default_radio", "Папка «Telenok» в системных «Загрузках»" },
	{ "lng_local_storage_device_telegram", "Кэш Телёнка" },
	{ "lng_local_storage_device_usage", "Телёнок занимает {percent} памяти устройства." },
	{ "lng_passcode_winhello_unlock", "Телёнок хочет разблокироваться через Windows Hello." },
	{ "lng_passcode_unlock_about", "Разблокируйте Телёнок, чтобы продолжить." },
	{ "lng_proxy_sponsor_about", "Этот канал показывает ваш прокси-сервер.\nЧтобы убрать его из списка чатов,\nотключите прокси в настройках Телёнка." },
	{ "lng_settings_faq", "Вопросы о Телёнке" },
	{ "lng_message_unsupported", "Ваша версия Телёнка не умеет показывать это сообщение. Обновите приложение." },
	{ "lng_stories_unsupported", "Эта история не поддерживается\nвашей версией Телёнка." },
	{ "lng_theme_editor_need_unlock", "Чтобы сохранить тему, разблокируйте Телёнок." },
	{ "lng_group_call_mac_input", "Разрешите Телёнку **Мониторинг ввода** в настройках конфиденциальности." },
	{ "lng_group_call_mac_accessibility", "Разрешите Телёнку **Универсальный доступ** в настройках конфиденциальности.\n\nВозможно, придётся перезапустить приложение." },
	{ "lng_group_call_mac_recording", "Разрешите Телёнку **Запись экрана** в настройках конфиденциальности." },
	{ "lng_no_mic_permission", "Телёнку нужен доступ к микрофону, чтобы вы могли звонить и записывать голосовые сообщения." },
	{ "lng_export_progress", "Это окно можно закрыть. Не выходите из Телёнка, пока экспорт данных не завершится." },
	{ "lng_mac_menu_show", "Показать Телёнок" },
	{ "lng_wallet_protection_passcode_about", "Подтверждайте все траты код-паролем Телёнка." },
	{ "lng_wallet_protection_open_about", "Любой, у кого есть доступ к вашему Телёнку, сможет потратить ваши средства." },
	{ "lng_wallet_protection_create_about", "Этот код-пароль защищает ключ кошелька на этом устройстве. Сам Телёнок он не блокирует, пока вы не включите это в Настройках." },
	{ "lng_wallet_protection_retained", "Телёнок не будет снова спрашивать {provider} 15 минут. {link}" },
	{ "lng_wallet_protection_hardware_unavailable", "Ключ кошелька на этом устройстве защищён через {provider}, а он сейчас недоступен. Перезапустите Телёнок и попробуйте снова или восстановите кошелёк из зашифрованной резервной копии Telegram либо по секретной фразе, чтобы защитить его иначе." },
	{ "lng_wallet_passcode_forgot_about", "Без код-пароля это устройство не может открыть сохранённые ключи кошелька. Можно удалить все ключи кошелька на этом устройстве вместе с код-паролем и продолжить пользоваться Телёнком — из аккаунта вы не выйдете." },
	{ "lng_premium_unavailable", "Эта функция доступна с подпиской **Telegram Premium**.\n\nВ Телёнке **Telegram Premium** не продаётся." },
	{ "lng_telenok_privacy_policy", "Политика конфиденциальности" },
	{ "lng_intro_qr_title", "Войдите по QR-коду" },
	{ "lng_intro_qr_step1", "Откройте Telegram или Телёнок на телефоне" },
	{ "lng_screen_reader_confirm_text", "Похоже, на компьютере работает программа чтения с экрана, поэтому Телёнок включил режим экранного диктора. Некоторые элементы могут вести себя непривычно.\n\nЕсли вы не пользуетесь такой программой, отключите этот режим." },
	{ "lng_language_not_ready_about", "В этом переводе ({lang_name}) нет текстов для компьютера. Дополнить его можно по ссылке: {link}." },
	{ "lng_terms_signup_sorry", "Без согласия с условиями Telegram зарегистрировать аккаунт нельзя." },
	{ "lng_terms_update_sorry", "Без согласия с новыми условиями Telegram пользоваться аккаунтом нельзя." },
	{ "lng_settings_color_link_name", "Телёнок" },
	{ "lng_call_box_about", "Вы пока никому не звонили." },
	{ "lng_call_status_group_invite", "Групповой звонок" },
	{ "lng_bot_no_scan_qr", "На компьютере считать QR-код для бота нельзя. Откройте этого бота на телефоне." },
	{ "lng_change_phone_error", "Изменить номер можно только на телефоне." },
	{ "lng_settings_suggestion_phone_number_change", "Изменить номер можно только на телефоне. {emoji}" },
	{ "lng_settings_suggestion_phone_number_about", "Чтобы вы всегда могли войти в Telegram, важно указать актуальный номер телефона." },
	{ "lng_age_verify_mobile", "Подтвердить возраст можно только на телефоне. Откройте этот материал там." },
	{ "lng_export_about_contacts", "Контакты, которые хранятся в вашем аккаунте Telegram." },
	{ "lng_export_about_frequent", "Кому вы чаще пишете. По этому списку Telegram подсказывает людей и ботов в поиске. Удалить его можно в настройках конфиденциальности: выключите подсказку частых контактов." },
	{ "lng_settings_peer_to_peer_about", "Если выключить peer-to-peer, звонки пойдут не напрямую, а через ретранслятор Телёнка или серверы Telegram. Собеседник не узнает ваш IP-адрес, но звук и видео могут стать хуже." },
	{ "lng_telenok_about_version", "Телёнок для компьютера {version}, сборка {build}" },
	{ "lng_telenok_app_name", "Телёнок" },
	{ "lng_telenok_licenses", "Лицензии" },
	{ "lng_telenok_licenses_about", "Телёнок сделан на основе программы Telegram Desktop с открытым кодом. Мы её изменили. Лицензия: GNU GPL версии 3 с исключением для OpenSSL, без гарантий." },
	{ "lng_telenok_licenses_source", "Исходный код" },
	{ "lng_telenok_licenses_full", "Полный текст лицензии" },
	{ "lng_telenok_ads_about", "Рекламу в каналах показывает Telegram. Телёнок не выбирает её и не получает за неё денег." },
	{ "lng_telenok_about_links", "Вопросы и поддержка: {support_link}.\nПолитика конфиденциальности: {privacy_link}." },
	{ "lng_telenok_stars_unavailable", "Звёзды в Телёнке не продаются." },
	{ "lng_telenok_bubble_tails", "Хвостики у сообщений" },
	{ "lng_telenok_routes_about", "Если Telegram не отвечает напрямую, Телёнок подключается через MTProxy. Соединение может пойти через серверы независимых провайдеров." },
	{ "lng_telenok_layer_title", "Telegram не отвечает напрямую" },
	{ "lng_telenok_layer_text", "Чтобы подключиться, приложение добавит второй слой шифрования MTProxy. Для этого используется {link} Telegram." },
	{ "lng_telenok_layer_text_link", "официальная технология" },
	{ "lng_telenok_layer_servers", "Соединение может пойти через серверы независимых провайдеров, не связанных с Telegram и Телёнком. Содержимое потока зашифровано." },
	{ "lng_telenok_layer_agree", "Усилить шифрование" },
	{ "lng_telenok_layer_connecting", "Подключаемся…" },
	{ "lng_telenok_layer_slow", "Сеть медленная, продолжаем подключаться" },
	{ "lng_telenok_layer_failed", "Не получается подключиться" },
	{ "lng_telenok_layer_again", "Повторить" },
	{ "lng_telenok_layer_notice_title", "Telegram не отвечает" },
	{ "lng_telenok_layer_notice_text", "Нажмите, чтобы усилить шифрование" },
	{ "lng_telenok_layer_about_title", "Как это работает" },
	{ "lng_telenok_layer_about_what", "Что происходит" },
	{ "lng_telenok_layer_about_what_text", "Telegram не ответил напрямую, так бывает в некоторых сетях. Телёнок шифрует соединение ещё раз и ведёт его через промежуточный сервер." },
	{ "lng_telenok_layer_about_mtproxy", "Что такое MTProxy" },
	{ "lng_telenok_layer_about_mtproxy_text", "Это технология самого Telegram, она есть и в официальном приложении." },
	{ "lng_telenok_layer_about_servers", "Кто держит серверы" },
	{ "lng_telenok_layer_about_servers_text", "В основном независимые провайдеры, есть и запасной сервер Телёнка. Телёнок сам находит рабочий сервер и меняет его, если тот перестал отвечать." },
	{ "lng_telenok_layer_about_sees", "Что видит сервер" },
	{ "lng_telenok_layer_about_sees_text", "То же, что и любой сайт: IP-адрес, время и объём данных. Содержимое потока для него зашифровано." },
	{ "lng_telenok_layer_about_off", "Как отключить" },
	{ "lng_telenok_layer_about_off_text", "В настройках, в любой момент." },
	{ "lng_telenok_layer_understood", "Понятно" },
	{ "lng_telenok_layer_setting", "Второй слой шифрования" },
	{ "lng_telenok_attach_invite", "Пригласить друга" },
	{ "lng_telenok_attach_invite_text", "Я пишу из Телёнка — это Telegram со стабильным соединением. Скачайте и общайтесь со мной там." },
	{ "lng_telenok_attach_invite_show", "«Пригласить друга» во вложениях" },
	{ "lng_telenok_look", "Вид" },
	{ "lng_telenok_look_telenok", "Телёнок" },
	{ "lng_telenok_look_telegram", "Как в Telegram" },
	{ "lng_telenok_look_about", "«Как в Telegram» — обычные цвета, размеры и сообщения, без панели внизу. Темы, обои и масштаб меняются в любом виде." },
	{ "lng_telenok_telegram_tab_bar", "Панель как в Telegram" },
	{ "lng_telenok_calls_tab", "Вкладка «Звонки»" },
	{ "lng_telenok_tab_chats", "Чаты" },
	{ "lng_telenok_tab_profile", "Профиль" },
	{ "lng_telenok_feed", "Лента" },
	{ "lng_telenok_feed_refresh", "Обновить" },
	{ "lng_telenok_feed_loading", "Загружаем посты…" },
	{ "lng_telenok_feed_empty_new", "Здесь появятся посты новых для вас каналов" },
	{ "lng_telenok_feed_read_more", "Подробнее" },
	{ "lng_telenok_guest_title", "Войдите, чтобы видеть свои чаты" },
	{ "lng_telenok_guest_about", "Ваши чаты, группы и каналы из Telegram будут здесь" },
	{ "lng_telenok_guest_phone", "Войти по номеру телефона" },
	{ "lng_telenok_guest_qr", "Войти по QR-коду" },
	{ "lng_telenok_guest_subscribe", "Войдите, чтобы подписаться" },
	{ "lng_telenok_guest_comment", "Войдите, чтобы комментировать" },
	{ "lng_telenok_guest_react", "Войдите, чтобы ставить реакции" },
	{ "lng_telenok_guest_not_now", "Не сейчас" },
	{ "lng_telenok_guest_login", "Войти" },
	{ "lng_telenok_feed_empty_following", "Подпишитесь на каналы — их посты появятся здесь" },
	{ "lng_telenok_feed_server", "Сервер ленты" },
	{ "lng_telenok_feed_server_about", "По умолчанию {address}. Пусто — без сервера." },
	{ "lng_telenok_feed_server_check", "Проверить" },
	{ "lng_telenok_feed_server_ok", "Сервер отвечает." },
	{ "lng_telenok_feed_server_status", "Ответ HTTP {status}." },
	{ "lng_telenok_feed_server_fail", "Не отвечает: {error}" },
	{ "lng_telenok_feed_server_bad", "Это не адрес http(s)." },
	{ "lng_telenok_feed_not_interested", "Не показывать такое" },
	{ "lng_telenok_feed_report", "Пожаловаться" },
	{ "lng_telenok_feed_report_spam", "Спам" },
	{ "lng_telenok_feed_report_violence", "Насилие" },
	{ "lng_telenok_feed_report_porn", "Порнография" },
	{ "lng_telenok_feed_report_illegal", "Незаконное" },
	{ "lng_telenok_feed_report_other", "Другое" },
	{ "lng_telenok_feed_report_sent", "Спасибо, мы проверим." },
	{ "lng_telenok_feed_hidden", "Этот пост больше не покажется." },
	{ "lng_telenok_feed_leave_channel", "Покинуть канал" },
	{ "lng_telenok_feed_open_telegram", "Открыть в Telegram" },
	{ "lng_telenok_feed_attachment", "Вложение" },
	{ "lng_telenok_thread_title", "Комментарии" },
	{ "lng_telenok_thread_empty", "Пока нет комментариев. Напишите первым" },
	{ "lng_telenok_thread_placeholder", "Комментарий" },
	{ "lng_telenok_thread_guest", "Чтобы писать и реагировать, подключите Telegram" },
	{ "lng_telenok_thread_hide", "Скрыть" },
	{ "lng_telenok_thread_delete", "Удалить" },
	{ "lng_telenok_thread_reply", "Ответить" },
	{ "lng_settings_faq_link", "https://telenok.me/ru/support" },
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

void ForEachBrandValue(
		const QString &languageId,
		Fn<void(const QByteArray &key, const QByteArray &value)> callback) {
	if (!IsRussian(languageId)) {
		return;
	}
	for (const auto &entry : kEntries) {
		callback(QByteArray(entry.key), QByteArray(entry.russian));
	}
}

bool LanguageOffered(const QString &languageId) {
	return (languageId == u"en"_q) || (languageId == u"ru"_q);
}

} // namespace Telenok
