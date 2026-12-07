import QtQuick
import "IslandStyle.js" as Style

// Two chat glyphs IslandIcon does not have, drawn the same way (24 px grid, 1.9 stroke, round caps).
Image {
    id: glyph
    property string iconName: "history"
    property color tint: Style.textSecondary
    readonly property var paths: ({
        "history": '<path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1"/><path d="M3.5 4.5v4h4"/><path d="M12 7.5V12l3 2"/>',
        "compose": '<path d="M11 4.5H6.5a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2V13"/><path d="M17.3 3.7a2 2 0 0 1 2.9 2.9L12.5 14.3 9 15l.7-3.5 7.6-7.8Z"/>'
    })
    source: "data:image/svg+xml," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="' + tint + '" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' + (paths[iconName] || paths.history) + '</svg>')
    sourceSize.width: width * 2
    sourceSize.height: height * 2
    fillMode: Image.PreserveAspectFit
    smooth: true
}
