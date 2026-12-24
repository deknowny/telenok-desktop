/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include <QtCore/QByteArray>
#include <QtCore/QObject>
#include <QtCore/QString>
#include <QtCore/QThread>
#include <QtCore/QUrl>

#include <algorithm>
#include <array>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "base/assertion.h"

#include <crl/crl.h>

#include "base/algorithm.h"
#include "base/basic_types.h"
#include "base/invoke_queued.h"
#include "base/weak_ptr.h"

// The application's log (logs.h) is not linked here: the lines go to stderr.
void CallStandLog(const QString &line);
#define LOG(msg) (CallStandLog(QString msg))
