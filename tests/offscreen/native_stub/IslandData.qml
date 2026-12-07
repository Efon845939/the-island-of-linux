import QtQuick
QtObject { property var sourceModel; property var entries: [ {id:"1",key:"a",summary:"Örnek gönderen",body:"Mesaj",applicationName:"Chrome",applicationIconName:"chrome",read:false} ]; property int unreadCount: 2; property var calendar: ({ events: [] }); function markRead(){} function clear(){} function forget(r){} function liveRow(r){return -1} function refreshCalendar(){} }
