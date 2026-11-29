# Телёнок Desktop (Telenok)

Форк [Telegram Desktop](https://github.com/telegramdesktop/tdesktop) для Windows и Linux. Это неофициальное
приложение для Telegram на Telegram API, оно не связано с Telegram. Лицензия та же, что у апстрима:
GPLv3 с исключением для OpenSSL ([LEGAL](LEGAL), [LICENSE](LICENSE)), поэтому исходники форка публикуются.

- База: тег апстрима `v7.4.7`, ветка `telenok-main`, апстрим подключён как remote `upstream`.
- macOS: быстрый вариант — iPad-сборка iOS-приложения на Apple silicon. Нативный клиент на Telegram-macOS
  будет позже (`~/Code/telenok-macos`). Этот форк на Mac не выпускаем.
- Выбор основы и план: `~/garvis-owner/telenok/desktop-base-2026-11-28.md`,
  `~/garvis-owner/telenok/ports-plan-2026-11-28.md`.

## Ключи api_id / api_hash

У Телёнка свои ключи, не ключи Telegram Desktop. В git их нет. Сборка читает их из
`telenok/secrets/api.env`: файл в `.gitignore`, права 600.

```sh
python3 -I telenok/make-api-env.py <путь к telegram.prod.json>   # → telenok/secrets/api.env, значения не печатает
```

Исходный JSON (`{"api_id": …, "api_hash": "…"}`) лежит в secrets Телёнка в garvis (`telenok/secrets/telegram.prod.json`).
На билд-хост `api.env` копируется через `scp`, права там тоже 600. Другой путь к файлу задаёт `TELENOK_API_ENV=/путь`.
В контейнер ключи попадают только через `docker --env-file`, в командной строке их нет. Ключи компилируются внутрь
бинаря (так устроен tdesktop), а значит, они есть в `out/CMakeCache.txt` на билд-хосте. Этот каталог не публикуется.

## Сборка

### Linux (официальный путь — Dockerfile `centos_env`)

Нужно: docker с buildx. poetry/jinja2 на хосте не обязательны: без них Dockerfile рендерится во временном
python-контейнере. Свободно должно быть **≥25 ГБ**: скрипт проверяет это перед стартом.

```sh
git clone --recursive <repo> telenok-desktop     # или rsync уже клонированного дерева
cd telenok-desktop
python3 -I telenok/make-api-env.py <telegram.prod.json>
telenok/build-linux.sh                            # → result/Telenok, result/telenok-build-stats.txt
rm -rf build-tmp                                  # кэш библиотек и дерево сборки, если повтор не нужен
```

Сборка рассчитана на общий сервер. Она идёт в собственном демоне BuildKit (`docker run`, контейнер `telenok-buildkitd`)
с ограничениями: 4 ядра через `--cpuset-cpus` (поэтому `make -j$(nproc)`, ninja и meson берут по 4 задачи),
`--cpus=4`, `--cpu-shares=128`, `nice 19`, один шаг за раз; `CMAKE_BUILD_PARALLEL_LEVEL` и потоки cargo тоже 4.
Общий builder хоста не используется. Всё временное лежит в `build-tmp/`: состояние демона (слои библиотек — это и
есть переиспользуемый «образ»), дерево cmake/ninja и Dockerfile. Библиотеки собираются как в CI апстрима
(`DEBUG= LTO=`).

**Первая сборка (newprod, 28.11, коммит `a7cb755655`):**

| | |
|---|---|
| всего | 8485 с (2 ч 21 мин): библиотеки ≈1 ч 20 мин, приложение 3655 с (1 ч 1 мин), 4 ядра |
| бинарь | 513 374 304 байта, sha256 `3464db7c47e553cb005c0fecaac4eb564ded15621e32bd472377cae57f35c990` |
| после `strip` | 302 256 112 байт, sha256 `095dac4d82fef2e2d24e3981fcc122075b07773d7579bcb72c6a2f2c3b17cfdb` |
| место | `build-tmp` 17,3 ГБ (из них дерево сборки 7,6 ГБ) |
| glibc | ≥ 2.28 |
| ошибки компиляции | нет |

**Второй круг ребрендинга (newprod, 28.11, коммит `3714ca6343`):** библиотеки собраны заново (кэша не было), затем
приложение. Первая попытка упала на одной ошибке (`gift_credits_box.cpp` без `main/main_session.h`), исправлено; повтор
собрал только приложение на готовых библиотеках и дереве ninja за 3000 с (50 мин). Бинарь 513 341 384 байта, sha256
`3430fe1bebfab77cb669d9a749d9d3acdb7e5a680456ff87604faf63eadee601`; после `strip` 302 227 440 байт, sha256
`416d1c8454192fc55a97707314333c01d6cca922dcdce82de0c9f1e03d8b7731`. `build-tmp` на пике 17,7 ГБ, после сборки удалён.
Внимание: при ошибке компиляции лог содержит командную строку g++ с `-DTDESKTOP_API_HASH=…`. Такой лог не копировать,
а удалить.

Для запуска нужны обычные библиотеки рабочего стола (gtk3/pango/cairo и т. п.). На сервере без GUI бинарь не стартует.

### Windows

Кросс-сборки с Linux апстрим не поддерживает. Собирать можно только MSVC на Windows:

- **GitHub Actions** — workflow апстрима `.github/workflows/win.yml` уже лежит в репо (`windows-latest`,
  VS Build Tools, `Telegram/build/prepare/win.bat`, кэш библиотек). Что нужно после создания репозитория владельцем:
  1. секреты репозитория `TELENOK_API_ID` и `TELENOK_API_HASH`;
  2. в шаге сборки заменить `-D TDESKTOP_API_TEST=ON` на
     `-D TDESKTOP_API_ID=${{ secrets.TELENOK_API_ID }} -D TDESKTOP_API_HASH=${{ secrets.TELENOK_API_HASH }}`;
  3. артефакт `out/Release/Telenok.exe`. Первая сборка библиотек на раннере идёт 2–4 ч, дальше их берёт кэш.
- Или Windows VM (≥8 ядер, 16 ГБ, 100 ГБ): `docs/building-win-x64.md` апстрима, ключи — те же `-D`.
- Установщик `Telegram/build/setup.iss` (Inno Setup) — имена Телёнка: продукт и ярлыки «Telenok», издатель «Telenok»,
  telenok.me, свой AppId (`core/version.h`, не Telegram Desktop), папка `%APPDATA%\Telenok` (она же папка данных),
  `Telenok.exe` и `modules\`, без `Updater.exe`, языки установщика ru/en, файл `telenok-setup-x64.<версия>.exe`.
  CI (`telenok-win.yml`, шаг «Installer») собирает его без подписи и кладёт в артефакт; подпись — `/DMySignTool=<имя>`.

Linux можно собирать и через `.github/workflows/linux.yml` (docker на `ubuntu-latest`), если на сервере не хватит места.

## Что изменено относительно апстрима

| Что | Где |
|---|---|
| Имя приложения «Telenok», файл `Telenok`/`Telenok.exe`, новый AppId Windows | `core/version.h`, `Telegram/CMakeLists.txt` (`output_name`) |
| Свои данные, отдельные от Telegram Desktop: `~/.local/share/TelenokDesktop`, `%APPDATA%\Telenok`; старый `~/.TelegramDesktop` не подхватывается | `core/launcher.cpp`, `platform/linux/specific_linux.cpp`, `platform/win/specific_win.cpp` (через `AppName`) |
| ID desktop-файла и D-Bus `me.telenok.desktop` (вместо `org.telegram.desktop`), desktop-файл, metainfo, service | `lib/xdg/me.telenok.desktop.*`, `Telegram/CMakeLists.txt`, `telegram.qrc`, `specific_linux.cpp` |
| AppUserModelID Windows `Telenok.TelenokDesktop`, ресурсы версии (Company/Product «Telenok») | `windows_app_user_model_id.cpp`, `Resources/winrc/*.rc` |
| Иконки: знак Телёнка из iOS (`Telenok.icon`), скруглённый квадрат: png 16…1024, `icon256.ico`, Mac `Images.xcassets` | `Resources/art/`, `Telegram/Telegram/Images.xcassets/` |
| Заголовки окна, «О программе», вход, меню «Quit/About» — «Telenok» | `window/*.cpp`, `boxes/about_box.cpp`, `intro/intro_start.cpp`, `platform/*/` |
| Тексты, где Telegram — имя *этого приложения*: 63 ключа en в `lang.strings` и 3 своих ключа `lng_telenok_*`. Русские тексты для них — из нашей таблицы: серверный языковой пакет для этих ключей не применяется (для прочих языков остаётся английский), а ключи, которых на сервере нет, получают русский текст сразу (`applyBrandDefaults`) | `Resources/langs/lang.strings`, `telenok/telenok_brand_strings.*`, `lang/lang_instance.cpp` (`applyValue`, `applyBrandDefaults`) |
| Значки трея (монохромные Windows/Linux, symbolic-иконки Linux), шаблон строки меню macOS, центр QR (вход, прокси, QR профиля), обложка приветствия — знак Телёнка (контуры `final-05`, как `Telenok.icon`) | `Resources/icons/tray_monochrome*.svg`, `mac_tray_icon*.png`, `intro_qr_plane*.png`, `intro_plane_*.png`, `plane_white.svg` |
| «Задать вопрос» и «Связаться с поддержкой» при выходе → сразу @suptelenokbot; «Вопросы о Телёнке» → telenok.me/{ru,en}/support; «Возможности Telegram» убраны; строка «Политика конфиденциальности» → telenok.me/{ru,en}/privacy | `settings/sections/settings_main.cpp`, `telenok/telenok_links.*` |
| «О программе»: версия Телёнка `TelenokVersionStr` (0.1.0) и рядом база апстрима; исходники — `github.com/deknowny/telenok-desktop` текстом (репозиторий приватный); поддержка и политика вместо Telegram FAQ; ссылки версии и подвал меню → telenok.me. `AppVersion` остаётся апстримовым (миграции данных, версия для серверов) | `boxes/about_box.cpp`, `core/version.h`, `core/application.cpp`, `window/window_main_menu.cpp` |
| Покупок нет: Premium не продаётся (`_premiumPossible` всегда false — штатный режим Telegram для стран без покупок; у аккаунта с Premium функции остаются), звёзды не продаются (тост «Звёзды в Телёнке не продаются», нет кнопок пополнения и «Подарить звёзды»), подарки скрыты. Тратить имеющиеся звёзды можно. Чужие значки Premium — как в стоке (по `premium_purchase_blocked` сервера) | `main/main_session.cpp`, `settings/sections/settings_credits.cpp`, `settings/settings_credits_graphics.cpp`, `boxes/star_gift_box.cpp`, `boxes/gift_credits_box.cpp`, `history/…`, `window/window_peer_menu.cpp` |
| Автообновление выключено всегда: апдейтер Telegram заменил бы Телёнок официальной сборкой | корневой `CMakeLists.txt` (`DESKTOP_APP_DISABLE_AUTOUPDATE` FORCE) |
| Языки интерфейса только ru и en (как iOS `cfc8b49cb0`): в списке, недавних и предложении языка («Continue in …») только они; `t.me/setlanguage` на другой язык ничего не делает | `lang/lang_cloud_manager.*` (`TelenokAllowedLanguage`), `boxes/language_box.cpp` |
| До 100 аккаунтов у всех, как iOS (в tdesktop 3, с Premium 6); строки «Аккаунты» в удвоенных лимитах Premium нет | `main/main_domain.h`, `boxes/premium_preview_box.cpp` |
| Ревью бренда Q-373 (iOS `de3c1f225c`): экран звёзд — «Звёзды Telegram» и «Звёзды в Телёнке не продаются» вместо «Купите звёзды…». Перка «Иконка приложения» и раздела «О Telegram Premium» в tdesktop нет | `settings/sections/settings_credits.cpp` |
| Установщик Windows с именами Телёнка (см. «Windows») | `Telegram/build/setup.iss`, `.github/workflows/telenok-win.yml` |
| Скрипт сборки Linux, ключи из gitignored env-файла | `telenok/build-linux.sh`, `telenok/make-api-env.py` |
| Нативная лента (OD-321, как на iOS): круглая кнопка «Лента» внизу списка чатов (и пункт главного меню) открывает раздел справа, на месте переписки, список чатов остаётся (Q-442); точка на кнопке — новые посты; шапка как iOS `TelenokFeedHeaderSwitch`: «Новое \| Подписки \| Мои» в капсуле и круглая кнопка «написать пост» («Новое» — подборка сервера: каналы, где читателя нет, и посты людей; «Подписки» — только свои каналы, Q-440). Каждый пост — одна карточка как iOS `TelenokFeedPostItem` (`PostCard`): и пост канала, прочитанный из Telegram, и пост человека из данных сервера. В карточке: имя в цвете автора, «+» подписки на аватаре, «Переслано из», текст с обрезкой и словом «Подробнее» (нажатие раскрывает), одна картинка во всю ширину, альбом рядом квадратов под текстом с «+N», превью ссылки (блок в цвете канала, картинка справа), реакции, время и просмотры, строка комментариев с лицами, кнопки поста, «Открыть в Telegram» для того, что карточка не рисует. Свайп тачпадом влево по посту канала — «Поделиться» (штатный диалог). Комментарии постов каналов — штатные треды обсуждения; посты людей — свой тред (`app_thread`: дерево, поле с кнопкой отправки, удалить / скрыть / пожаловаться). Меню поста по правому клику: «Не показывать», «Пожаловаться», «Покинуть канал» (штатный диалог). Демо для CI-снимков — `TELENOK_FEED_DEMO` (посты отладочного аккаунта iOS), язык до входа — `TELENOK_LANG`. Сервер по умолчанию `https://api.telenok.me` (OD-323). Протокол сервера ленты `/v1` (вход по initData бота @telenokapp, события пачками, профиль интересов, inline-запасной канал, подписанный конфиг) — на C++ по смыслу iOS `TelenokFeedProtocol`; проверка — `test_telenok_feed`. Правки tdesktop: пункт меню и кнопка в списке чатов, два хука `ListDelegate` (`listHidesDates`, `listFillContextMenu`; лента их больше не использует), помечены `// Telenok:` | `telenok/feed/`, `telenok/telenok_brand_strings.cpp`, `history/view/history_view_list_widget.*`, `window/window_main_menu.cpp`, `dialogs/dialogs_widget.cpp`, `tests/test_telenok_feed.cpp`, `cmake/test_telenok_feed.cmake`, `.github/scripts/telenok-screens.sh` |
| Проверка компиляции своих файлов без полного дерева приложения (тот же образ библиотек `centos_env`) | `telenok/check-linux.sh` |

Правило ребрендинга то же, что в iOS (`~/garvis-owner/telenok/rebrand-2026-11-26/inventory.md`): Telegram как имя
приложения меняем на Телёнок. Telegram как сеть, аккаунт, облако или сервис (Premium, звёзды, «код придёт в Telegram»)
оставляем.

## Что дальше

1. **Проверить сборку Linux на рабочем столе:** запуск, вход, имя, иконка, русские строки. Сборка 28.11 лежит в
   `~/garvis-owner/telenok/builds/desktop-linux-2026-11-28/`.
2. **Ребрендинг, осталось:** ограничить список языков ru/en; установщик Windows; страница истории версий Телёнка
   (сейчас ссылки версии ведут на telenok.me); опубликовать исходники (GPL) — ссылка в «О программе» пока текстом,
   репозиторий приватный.
3. **Сеть — два трека параллельно** (решение лида 28.11, OD-280/OD-291):
   - (1) mthell как локальный MTProxy внутри приложения: tdesktop ходит через него штатной поддержкой MTProxy,
     ядро не трогаем;
   - (2) полная замена MTP tdesktop (`SessionPrivate` и соединения) на mthell через C ABI `mtproto_engine.h`.
     Будут флаг движка и автооткат на встроенный MTProto. Оценка — в `desktop-base-2026-11-28.md`.
4. **Лента:** карточка как iOS (см. таблицу выше). Осталось до паритета с iOS: раскладка по «визуальности» (сейчас всегда как у iOS по умолчанию, v 0.2, кроме одной картинки — она во всю ширину), видео и превью ссылки с большой картинкой, лучший комментарий под постом, проверить свайп «Поделиться» на живом тачпаде (в CI его нет), лента после входа вживую (CI снимает только демо).
5. **Звонки:** двойники TURN на 127.0.0.1 (`telenok-relay` ffi) там же, где tdesktop собирает список серверов
   из `phoneCall.connections`.
