import QtQuick
Canvas {
    id: icon
    property string name: "library"
    property color tint: "#b8b8b8"
    implicitWidth: 20; implicitHeight: 20
    onNameChanged: requestPaint()
    onTintChanged: requestPaint()
    onPaint: {
        const c = getContext("2d"); c.reset(); c.scale(width / 24, height / 24);
        c.strokeStyle = tint; c.lineWidth = 1.6; c.lineCap = "round"; c.lineJoin = "round";
        function line(points) { c.beginPath(); c.moveTo(points[0],points[1]); for(let i=2;i<points.length;i+=2)c.lineTo(points[i],points[i+1]); c.stroke(); }
        function box(x,y,w,h) { c.strokeRect(x,y,w,h); }
        function circle(x,y,r) { c.beginPath(); c.arc(x,y,r,0,Math.PI*2); c.stroke(); }
        switch(name) {
        case "search": circle(10,10,6); line([15,15,21,21]); break;
        case "play": line([8,5,19,12,8,19,8,5]); break;
        case "pause": line([9,6,9,18]); line([15,6,15,18]); break;
        case "stop": box(6,6,12,12); break;
        case "back": line([14,5,7,12,14,19]); break;
        case "next": line([6,5,16,12,6,19,6,5]); line([19,5,19,19]); break;
        case "previous": line([18,5,8,12,18,19,18,5]); line([5,5,5,19]); break;
        case "plus": line([12,5,12,19]); line([5,12,19,12]); break;
        case "close": line([6,6,18,18]); line([18,6,6,18]); break;
        case "folder": line([3,7,3,19,21,19,21,7,12,7,10,4,3,4,3,7]); break;
        case "music": line([10,17,10,5,20,3,20,15]); circle(7,18,3); circle(17,16,3); break;
        case "history": circle(12,12,9); line([12,6,12,12,16,14]); break;
        case "heart": c.beginPath();c.moveTo(12,20);c.bezierCurveTo(0,13,2,3,8,5);c.lineTo(12,8);c.lineTo(16,5);c.bezierCurveTo(22,3,24,13,12,20);c.stroke();break;
        case "film": box(3,4,18,16); line([7,4,7,20]); line([17,4,17,20]); line([3,9,7,9]); line([3,15,7,15]); line([17,9,21,9]); line([17,15,21,15]); break;
        case "tv": box(3,6,18,13); line([8,2,12,6,16,2]); break;
        case "server": box(4,4,16,6); box(4,14,16,6); line([7,7,8,7]); line([7,17,8,17]); break;
        case "settings": line([4,7,20,7]);line([4,17,20,17]);circle(9,7,3);circle(16,17,3);break;
        case "globe": circle(12,12,9);line([3,12,21,12]);c.beginPath();c.ellipse(12,12,4,9,0,0,Math.PI*2);c.stroke();break;
        case "volume": line([3,9,7,9,12,5,12,19,7,15,3,15,3,9]);c.beginPath();c.arc(12,12,7,-.7,.7);c.stroke();break;
        case "fullscreen": line([9,3,3,3,3,9]);line([15,3,21,3,21,9]);line([3,15,3,21,9,21]);line([21,15,21,21,15,21]);break;
        case "refresh": c.beginPath();c.arc(12,12,8,.5,5.7);c.stroke();line([15,3,20,5,19,10]);break;
        default: box(4,4,6,16);box(14,4,6,16);break;
        }
    }
}
