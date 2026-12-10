// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QFileInfo>
#include <QStandardPaths>
#include <QString>

inline QString resolveIslandPython() {
#ifdef ISLAND_PYTHON_BIN
    return QStringLiteral(ISLAND_PYTHON_BIN);
#else
    const QString systemPy = QStringLiteral("/usr/bin/python3");
    if (QFileInfo::exists(systemPy)) {
        return systemPy;
    }
    const QString pathPy = QStandardPaths::findExecutable(QStringLiteral("python3"));
    return pathPy.isEmpty() ? systemPy : pathPy;
#endif
}
