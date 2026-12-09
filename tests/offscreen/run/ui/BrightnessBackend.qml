import QtQuick
import org.kde.plasma.private.brightnesscontrolplugin as Brightness
QtObject {
    id: backend
    property var control: Brightness.ScreenBrightnessControl { isSilent: true }
    property int revision: 0
    property int lastRaw: -1
    property double suppressFeedbackUntilMs: 0
    signal feedbackRequested()
    onDisplayChanged: {
        if(!available){lastRaw=-1;return;}
        const next=display.value;
        if(lastRaw>=0 && lastRaw!==next && Date.now()>=suppressFeedbackUntilMs)feedbackRequested();
        lastRaw=next;
    }
    readonly property var displays: control.displays
    readonly property var display: {
        const dependency=revision;
        let fallback=null;
        // Native roles verified against this laptop's installed KDE model.
        for(let i=0;i<displays.rowCount();i++){
            const idx=displays.index(i,0);
            const entry={name:displays.data(idx,256),internal:displays.data(idx,257),value:displays.data(idx,258),maximum:displays.data(idx,259)};
            if(!fallback)fallback=entry;
            if(entry.internal)return entry;
        }
        return fallback;
    }
    readonly property bool available: !!display && display.maximum>0
    readonly property int percent: available ? Math.round(display.value/display.maximum*100) : 0
    property var changes: Connections {
        target: backend.displays
        function onDataChanged(){backend.revision++;}
        function onRowsInserted(){backend.revision++;}
        function onRowsRemoved(){backend.revision++;}
        function onModelReset(){backend.revision++;}
    }
    function clampPercent(value){
        return Math.max(1,Math.min(100,Math.round(Number(value)||0)));
    }
    function setPercent(value){
        if(!available)return;
        control.setBrightness(display.name,Math.round(clampPercent(value)/100*display.maximum));
    }
    function setPercentSilent(value){
        suppressFeedbackUntilMs=Date.now()+700;
        setPercent(value);
    }
}
