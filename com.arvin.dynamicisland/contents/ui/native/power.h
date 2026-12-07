// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QObject>
#include <QGuiApplication>
#include <QPointer>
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
