// Shared, mutable helper replies for the offscreen harness (one instance per engine: .pragma library).
// Harness.qml changes `power` to switch scenarios; LinuxTools.qml reads it on every refresh.
.pragma library
var power = {
    state: { ac: true, charge: "plugged", level: 80, status: "Not charging", threshold: 80 },
    platformProfile: "quiet", platformChoices: ["quiet", "balanced", "performance"],
    fans: [ { label: "İşlemci", rpm: 0 }, { label: "Ekran kartı", rpm: 0 } ],
    cpuPercent: 18, ramPercent: 54, gpuPercent: 27, vramUsedMb: 5583, vramTotalMb: 8192
};
function powerstate() { return Object.assign({ kind: "powerstate" }, power); }
