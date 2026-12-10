// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QObject>
#include <QDBusConnection>

class LauncherBridge : public QObject {
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.efon.IslandLauncher")
public:
    explicit LauncherBridge(QObject* parent = nullptr) : QObject(parent) {
        auto bus = QDBusConnection::sessionBus();
        bus.registerService(QStringLiteral("org.efon.IslandLauncher"));
        bus.registerObject(QStringLiteral("/Launcher"), this, QDBusConnection::ExportScriptableSlots);
    }
    ~LauncherBridge() override {
        auto bus = QDBusConnection::sessionBus();
        if (bus.objectRegisteredAt(QStringLiteral("/Launcher")) == this) {
            bus.unregisterObject(QStringLiteral("/Launcher"));
            bus.unregisterService(QStringLiteral("org.efon.IslandLauncher"));
        }
    }
signals:
    void openRequested();
    void emojiRequested(int cursorX, int cursorY);
public slots:
    Q_SCRIPTABLE void open() { emit openRequested(); }
    Q_SCRIPTABLE void openEmoji(int cursorX, int cursorY) { emit emojiRequested(cursorX, cursorY); }
};
