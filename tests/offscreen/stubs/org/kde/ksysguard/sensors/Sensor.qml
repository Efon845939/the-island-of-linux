import QtQuick
QtObject { property string sensorId; property int updateRateLimit; property bool enabled; property var value: sensorId.indexOf("cpu")>=0 ? 18 : 38 }
