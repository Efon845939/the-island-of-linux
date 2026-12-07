import QtQuick
import QtQuick.Window
import "ui"
// Real AssistantBackend + ChatHistory + OllamaView, outside Plasma. chat_test.py sets baseUrl before
// the backend completes (a closed port for the offline part, the real Ollama only with --live).
Window {
    id: win; width: 520; height: 560; visible: true; color: "#000000"
    property string baseUrl: "http://127.0.0.1:9"
    property string startModel: ""
    property bool viewShown: true
    // OpenAI-compatible servers: test ports only (closed port 9 unless chat_test.py starts its mock server).
    property var testPorts: ({ llamacpp: 9, lmstudio: 9, jan: 9 })
    property string startServer: "ollama"
    property string janKey: ""
    property var savedModels: ({})
    QtObject {
        id: mockRoot; objectName: "mockRoot"
        property var preferences: ({})
        function setting(key, fallback) { return preferences[key] === undefined ? fallback : preferences[key]; }
        property bool reduceMotion: true
        property int activeTab: 5
        property var assistant: backend
    }
    AssistantBackend { id: backend; objectName: "backend"; baseUrl: win.baseUrl; model: win.startModel; activeTab: mockRoot.activeTab; testPorts: win.testPorts; configuredServer: win.startServer; janKey: win.janKey; savedModels: win.savedModels }
    Rectangle { anchors.fill: parent; anchors.margins: 12; radius: 22; color: "#0a0a0a" }
    Loader {
        id: page
        anchors.fill: parent; anchors.margins: 28
        active: win.viewShown
        sourceComponent: Component { OllamaView { objectName: "chatView"; rootItem: mockRoot } }
    }
    property alias root: mockRoot
    property alias assistant: backend
    property alias view: page.item
}
