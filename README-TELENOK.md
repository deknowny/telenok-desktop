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

### Linux (официальный путь — docker `centos_env`)

Нужно: docker, poetry, **~60+ ГБ свободного места** под docker. Первая сборка образа идёт часы: в нём собираются
Qt, WebRTC, FFmpeg и остальные библиотеки. Потом образ переиспользуется, и сборка самого приложения занимает
десятки минут.

```sh
git clone --recursive <repo> telenok-desktop     # или rsync уже клонированного дерева
cd telenok-desktop
telenok/build-linux.sh                            # образ tdesktop:centos_env, если его нет, затем приложение
```

Скрипт собирает образ, если его ещё нет (`poetry run gen_dockerfile | docker build`). Затем приложение собирается
штатным `Telegram/build/docker/centos_env/build.sh`. Результат — `out/Release/Telenok`.
Время сборки, размер бинаря и sha256 дописываются в `out/telenok-build-stats.txt`. По этим числам потом сравним
сборку на mthell и на родном движке.

### Windows

Кросс-сборки с Linux апстрим не поддерживает. Собирать можно только MSVC на Windows:

- **GitHub Actions** — workflow апстрима `.github/workflows/win.yml` уже лежит в репо (`windows-latest`,
  VS Build Tools, `Telegram/build/prepare/win.bat`, кэш библиотек). Что нужно после создания репозитория владельцем:
  1. секреты репозитория `TELENOK_API_ID` и `TELENOK_API_HASH`;
  2. в шаге сборки заменить `-D TDESKTOP_API_TEST=ON` на
     `-D TDESKTOP_API_ID=${{ secrets.TELENOK_API_ID }} -D TDESKTOP_API_HASH=${{ secrets.TELENOK_API_HASH }}`;
  3. артефакт `out/Release/Telenok.exe`. Первая сборка библиотек на раннере идёт 2–4 ч, дальше их берёт кэш.
- Или Windows VM (≥8 ядер, 16 ГБ, 100 ГБ): `docs/building-win-x64.md` апстрима, ключи — те же `-D`.
- Установщик (`Telegram/build/setup.iss`) пока не переименован: в нём имена «Telegram Desktop» и `Telegram.exe`.
  Это шаг Windows-выпуска.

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
| Тексты, где Telegram — имя *этого приложения*: 29 ключей en в `lang.strings`. Русские тексты для них — из нашей таблицы: серверный языковой пакет для этих ключей не применяется (для прочих языков остаётся английский) | `Resources/langs/lang.strings`, `telenok/telenok_brand_strings.*`, `lang/lang_instance.cpp` (`applyValue`) |
| Автообновление выключено всегда: апдейтер Telegram заменил бы Телёнок официальной сборкой | корневой `CMakeLists.txt` (`DESKTOP_APP_DISABLE_AUTOUPDATE` FORCE) |
| Скрипт сборки Linux, ключи из gitignored env-файла | `telenok/build-linux.sh`, `telenok/make-api-env.py` |

Правило ребрендинга то же, что в iOS (`~/garvis-owner/telenok/rebrand-2026-11-26/inventory.md`): Telegram как имя
приложения меняем на Телёнок. Telegram как сеть, аккаунт, облако или сервис (Premium, звёзды, «код придёт в Telegram»)
оставляем.

## Что дальше

1. **Первая сборка Linux** — на хосте, где свободно ≥60 ГБ. На newprod 28.11 было свободно 21 ГБ, поэтому сборку
   не запускали.
2. **Ребрендинг, второй круг:** монохромные значки трея и Linux (`Resources/icons/tray_monochrome*.svg` пока
   самолётик); самолётик в QR при входе; «Задать вопрос» → @suptelenokbot, убрать «Telegram FAQ / Features»;
   ссылка на исходники в «О программе» (`lng_about_text2`) — на наш репозиторий после его создания; скрыть покупки
   Premium/звёзд/Fragment по образцу iOS; ограничить список языков ru/en; установщик Windows.
3. **Сеть — два трека параллельно** (решение лида 28.11, OD-280/OD-291):
   - (1) mthell как локальный MTProxy внутри приложения: tdesktop ходит через него штатной поддержкой MTProxy,
     ядро не трогаем;
   - (2) полная замена MTP tdesktop (`SessionPrivate` и соединения) на mthell через C ABI `mtproto_engine.h`.
     Будут флаг движка и автооткат на встроенный MTProto. Оценка — в `desktop-base-2026-11-28.md`.
4. **Лента:** сначала WebView с Mini App ленты, потом нативная (протокол `TelenokFeedProtocol` перенести на C++).
5. **Звонки:** двойники TURN на 127.0.0.1 (`telenok-relay` ffi) там же, где tdesktop собирает список серверов
   из `phoneCall.connections`.
