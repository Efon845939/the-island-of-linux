import QtQuick

QtObject {
    property bool running: false
    property string outputText: ""
    property string cwd: ""
    property int exitCode: 0
    function start(dir) { cwd = String(dir || "/home/user"); running = true; outputText = cwd + " $ "; }
    function stop() { running = false; outputText = ""; }
    function sendCommand(cmd) { if (running) outputText += String(cmd || "") + "\n" + cwd + " $ "; }
    function sendInterrupt() { if (running) outputText += "^C\n"; }
    function clear() { outputText = ""; }
}
