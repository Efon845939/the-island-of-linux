// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QObject>
#include <QGuiApplication>
#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusMessage>
#include <QPointer>
#include <QProcess>
#include <QScreen>
#include <KScreenDpms/Dpms>
class ScreenPower : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool available READ available NOTIFY stateChanged)
    Q_PROPERTY(bool off READ off NOTIFY stateChanged)
public:
    explicit ScreenPower(QObject* parent=nullptr):QObject(parent) {
        if(!QGuiApplication::platformName().startsWith("wayland"))return;
        m_dpms=new KScreen::Dpms(this);
        connect(m_dpms,&KScreen::Dpms::supportedChanged,this,[this]{emit stateChanged();});
        connect(m_dpms,&KScreen::Dpms::modeChanged,this,[this](KScreen::Dpms::Mode mode,QScreen* screen){
            if(screen!=target())return;
            m_off=mode!=KScreen::Dpms::On;emit stateChanged();
        });
    }
    bool available()const{return m_dpms && m_dpms->isSupported()&&target();}
    bool off()const{return m_off;}
    Q_INVOKABLE void toggle(){if(available())m_dpms->switchMode(m_off?KScreen::Dpms::On:KScreen::Dpms::Off,{target()});}
    Q_INVOKABLE bool lockScreen(){
        auto bus=QDBusConnection::sessionBus();
        if(bus.isConnected() && bus.interface()){
            if(bus.interface()->isServiceRegistered(QStringLiteral("org.freedesktop.ScreenSaver"))){
                return bus.send(QDBusMessage::createMethodCall(QStringLiteral("org.freedesktop.ScreenSaver"),QStringLiteral("/ScreenSaver"),QStringLiteral("org.freedesktop.ScreenSaver"),QStringLiteral("Lock")));
            }
            if(bus.interface()->isServiceRegistered(QStringLiteral("org.gnome.ScreenSaver"))){
                return bus.send(QDBusMessage::createMethodCall(QStringLiteral("org.gnome.ScreenSaver"),QStringLiteral("/org/gnome/ScreenSaver"),QStringLiteral("org.gnome.ScreenSaver"),QStringLiteral("Lock")));
            }
        }
        const QString sid=qEnvironmentVariable("XDG_SESSION_ID").trimmed();
        if(!sid.isEmpty() && QProcess::startDetached(QStringLiteral("loginctl"),{QStringLiteral("lock-session"),sid}))return true;
        return QProcess::startDetached(QStringLiteral("loginctl"),{QStringLiteral("lock-sessions")});
    }
signals:void stateChanged();
private:
    QScreen* target()const {
        for(auto* screen:QGuiApplication::screens()){
            const auto name=screen->name();
            if(name.startsWith("eDP")||name.startsWith("LVDS")||name.startsWith("DSI"))return screen;
        }
        return QGuiApplication::primaryScreen();
    }
    KScreen::Dpms* m_dpms=nullptr;bool m_off=false;
};
