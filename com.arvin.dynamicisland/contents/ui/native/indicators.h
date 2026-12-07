// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QObject>
#include <QPointer>
#include <QTimer>
#include <QRect>
#include <QDBusConnection>
#include <QMetaObject>

// Replace only the current process's existing OSD endpoint; restore it on unload.
class SystemIndicators : public QObject {
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface","org.kde.osdService")
    Q_PROPERTY(bool routeOsd READ routeOsd WRITE setRouteOsd NOTIFY routeOsdChanged)
    Q_PROPERTY(bool routed READ routed NOTIFY routedChanged)
public:
    explicit SystemIndicators(QObject* parent=nullptr):QObject(parent){}
    ~SystemIndicators()override{release();}
    bool routeOsd()const{return m_enabled;}
    bool routed()const{return m_routed;}
    void setRouteOsd(bool enabled){
        if(m_enabled==enabled)return;
        m_enabled=enabled;emit routeOsdChanged();
        if(enabled)QTimer::singleShot(0,this,[this]{acquire();});else release();
    }
signals:
    void routeOsdChanged();void routedChanged();
    void indicator(const QString& icon,const QString& label,int value,int maximum);
    void osdProgress(const QString& icon,int percent,int maximumPercent,const QString& additionalText);
    void osdText(const QString& icon,const QString& text);
public slots:
    void brightnessChanged(int percent){progress("video-display-brightness","Ekran parlaklığı",percent,100);}
    void screenBrightnessChanged(int percent,const QString&,const QString&,int,const QRect&){brightnessChanged(percent);}
    void keyboardBrightnessChanged(int percent){progress("input-keyboard-brightness","Klavye parlaklığı",percent,100);}
    void volumeChanged(int percent){volumeChanged(percent,100);}
    void volumeChanged(int percent,int maximumPercent){progress(percent>0?"audio-volume-high":"audio-volume-muted","Ses",percent,maximumPercent);}
    void microphoneVolumeChanged(int percent){progress(percent>0?"microphone-sensitivity-high":"microphone-sensitivity-muted","Mikrofon",percent,100);}
    void mediaPlayerVolumeChanged(int percent,const QString& playerName,const QString& icon){progress(icon,playerName,percent,100);}
    void powerProfileChanged(const QString& profile){
        text("speedometer",profile=="performance"?"Fan · Performans":profile=="power-saver"?"Fan · Sessiz":"Fan · Dengeli");
    }
    void showText(const QString& icon,const QString& value){
        const QString trimmed=value.trimmed();
        if(trimmed.isEmpty()){hide();return;}
        text(icon,trimmed);
    }
    void kbdLayoutChanged(const QString& value){text("input-keyboard-layout",value.trimmed());}
    void virtualDesktopChanged(const QString& value){text("virtual-desktops",value.trimmed());}
    void touchpadEnabledChanged(bool value){text(value?"input-touchpad-on":"input-touchpad-off",value?"Touchpad Açık":"Touchpad Kapalı");}
    void wifiEnabledChanged(bool value){text(value?"network-wireless-on":"network-wireless-off",value?"Wi-Fi Açık":"Wi-Fi Kapalı");}
    void bluetoothEnabledChanged(bool value){text(value?"preferences-system-bluetooth":"preferences-system-bluetooth-inactive",value?"Bluetooth Açık":"Bluetooth Kapalı");}
    void wwanEnabledChanged(bool value){text(value?"network-mobile-on":"network-mobile-off",value?"Hücresel Açık":"Hücresel Kapalı");}
    void virtualKeyboardEnabledChanged(bool value){text(value?"input-keyboard-virtual-on":"input-keyboard-virtual-off",value?"Sanal Klavye":"Sanal Klavye Kapalı");}
    void powerManagementInhibitedChanged(bool value){text(value?"caffeine-on":"caffeine-off",value?"Uyanık":"Normal");}
    void hide(){if(m_original)QMetaObject::invokeMethod(m_original,"hide",Qt::DirectConnection);}
private:
    void progress(const QString& icon,const QString& label,int value,int maximum){
        maximum=std::max(1,maximum);value=std::clamp(value,0,maximum);
        emit osdProgress(icon,value,maximum,label);emit indicator(icon,label,value,maximum);
    }
    void text(const QString& icon,const QString& value){emit osdText(icon,value);emit indicator(icon,value,-1,100);}
    void forwardBool(const char* method,bool value){if(m_original)QMetaObject::invokeMethod(m_original,method,Qt::DirectConnection,Q_ARG(bool,value));}
    void forwardString(const char* method,const QString& value){if(m_original)QMetaObject::invokeMethod(m_original,method,Qt::DirectConnection,Q_ARG(QString,value));}
    void acquire(){
        if(!m_enabled||m_routed)return;
        auto bus=QDBusConnection::sessionBus();
        auto* original=bus.objectRegisteredAt(path());
        if(!original||qobject_cast<SystemIndicators*>(original))return;
        QMetaObject::invokeMethod(original,"hide",Qt::DirectConnection);
        m_original=original;bus.unregisterObject(path());
        m_routed=bus.registerObject(path(),this,QDBusConnection::ExportAllSlots|QDBusConnection::ExportAllSignals);
        if(!m_routed)bus.registerObject(path(),original,QDBusConnection::ExportAllSlots|QDBusConnection::ExportAllSignals);
        emit routedChanged();
    }
    void release(){
        if(!m_routed)return;
        auto bus=QDBusConnection::sessionBus();
        if(bus.objectRegisteredAt(path())==this){bus.unregisterObject(path());if(m_original)bus.registerObject(path(),m_original,QDBusConnection::ExportAllSlots|QDBusConnection::ExportAllSignals);}
        m_routed=false;m_original=nullptr;emit routedChanged();
    }
    static QString path(){return QStringLiteral("/org/kde/osdService");}
    bool m_enabled=false,m_routed=false;QPointer<QObject> m_original;
};
