import QtQuick
import "Fixtures.js" as Fixtures
QtObject {
  property url helper; property bool busy: false; property bool changing: false; property string error: ""; property string message: ""
  property var data: ({})
  signal changed(); signal confirmationReady(var item)
  readonly property var fixtures: ({
    aiclean: { available: true },
    apps: { kind: "apps", items: [
      { id: "firefox.desktop", title: "Firefox", subtitle: "Web tarayıcısı", icon: "firefox", search: "firefox web tarayıcısı" },
      { id: "org.kde.dolphin.desktop", title: "Dolphin", subtitle: "Dosya yöneticisi", icon: "system-file-manager", search: "dolphin dosya yöneticisi" },
      { id: "org.kde.konsole.desktop", title: "Konsole", subtitle: "Uçbirim", icon: "utilities-terminal", search: "konsole uçbirim terminal" },
      { id: "org.kde.kate.desktop", title: "Kate", subtitle: "Metin düzenleyici", icon: "kate", search: "kate metin düzenleyici" },
      { id: "org.kde.discover.desktop", title: "Discover", subtitle: "Yazılım merkezi", icon: "plasmadiscover", search: "discover yazılım merkezi" } ] },
    files: { tool: 'prepare', path: '/home/user/Notlar/liste.txt', exists: true, sha256: 'abc', diff: ['@@ -1,3 +1,3 @@', ' süt', '-ekmek', '+tam buğday ekmeği', ' yumurta'] },
    netmenu: { wifiEnabled: true, wired: { connected: true, name: "Kablolu bağlantı 1", device: "enp3s0" }, networks: [
      { ssid: "FiberHome_5G", signal: 82, secure: true, active: true, saved: true },
      { ssid: "Komsu_Wifi", signal: 61, secure: true, active: false, saved: false },
      { ssid: "Okul", signal: 44, secure: true, active: false, saved: true },
      { ssid: "Kafe", signal: 30, secure: false, active: false, saved: false },
      { ssid: "Baska", signal: 22, secure: true, active: false, saved: false } ] },
    btmenu: { enabled: true, devices: [ { address: "AA:BB:CC:DD:EE:FF", name: "Arctis 9", connected: true }, { address: "AA:BB:CC:DD:EE:00", name: "Telefon", connected: false } ] },
    powermenu: { profiles: ["power-saver","balanced","performance"], profile: "balanced", blocked: false, batteries: [
      { id: "/sys/class/power_supply/BAT0", name: "Pil", laptop: true, status: "Charging", level: 57, minutes: 26, health: 74 },
      { id: "x", name: "Arctis 9", laptop: false, status: "Discharging", level: 30 } ] }
  })
  function refresh(kind) {
    if (kind === "powerstate") data = Fixtures.powerstate();
    else if (kind === "powermenu") {
      const reply = Object.assign({}, fixtures.powermenu, Fixtures.power, { kind: "powermenu" });
      // The laptop battery row follows the scenario's sysfs state.
      reply.batteries = fixtures.powermenu.batteries.map(row => {
        if (!row.laptop) return row;
        const next = Object.assign({}, row, { status: Fixtures.power.state.status, level: Fixtures.power.state.level });
        if (next.status !== "Charging" && next.status !== "Discharging") delete next.minutes;   // like battery_details()
        return next;
      });
      data = reply;
    }
    else if (fixtures[kind]) data = fixtures[kind];
    changed();
  }
  function query(kind, id) { console.log("QUERY", kind, id); refresh(kind) }
  function act(kind, op, id) { console.log("ACT", kind, op, id); }
  function dismiss() {}
}
