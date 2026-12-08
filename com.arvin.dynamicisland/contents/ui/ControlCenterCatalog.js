// SPDX-License-Identifier: GPL-3.0-or-later
.pragma library
.import "I18n.js" as I18n

var defaultGroupOrder = ["home", "media", "connectivity", "display", "schedule"];
var defaultGroupOrderString = "home,media,connectivity,display,schedule";

var groupCatalog = {
    home: { id: "home", titleKey: "cc.group.home", fallback: "Controls", icon: "control-center" },
    media: { id: "media", titleKey: "cc.group.media", fallback: "Media", icon: "music" },
    connectivity: { id: "connectivity", titleKey: "cc.group.connectivity", fallback: "Network & Power", icon: "wifi" },
    display: { id: "display", titleKey: "cc.group.display", fallback: "Display & Audio", icon: "sun" },
    schedule: { id: "schedule", titleKey: "cc.group.schedule", fallback: "Weather & Schedule", icon: "calendar" }
};

var tileCatalog = [
    { id: "wifi", titleKey: "cc.tile.wifi", fallback: "Wi-Fi / Ethernet", icon: "wifi" },
    { id: "bluetooth", titleKey: "cc.tile.bluetooth", fallback: "Bluetooth", icon: "bluetooth" },
    { id: "battery", titleKey: "cc.tile.battery", fallback: "Battery & Power", icon: "battery" },
    { id: "notifications", titleKey: "cc.tile.notifications", fallback: "Notifications", icon: "bell" },
    { id: "dnd", titleKey: "cc.tile.dnd", fallback: "Do Not Disturb", icon: "bell-off" },
    { id: "gamemode", titleKey: "cc.tile.gamemode", fallback: "Game Mode", icon: "gamepad" },
    { id: "volume", titleKey: "cc.tile.volume", fallback: "Volume Slider", icon: "volume" },
    { id: "brightness", titleKey: "cc.tile.brightness", fallback: "Display Brightness", icon: "sun" },
    { id: "kb_brightness", titleKey: "cc.tile.kb_brightness", fallback: "Keyboard Backlight", icon: "keyboard-brightness" },
    { id: "media", titleKey: "cc.tile.media", fallback: "Now Playing Card", icon: "music" },
    { id: "recording", titleKey: "cc.tile.recording", fallback: "Recorder Card", icon: "record" }
];

function parseCsv(value) {
    var out = [];
    var seen = {};
    var parts = String(value === undefined || value === null ? "" : value).split(",");
    for (var i = 0; i < parts.length; i++) {
        var token = parts[i].trim();
        if (token && !seen[token]) {
            seen[token] = true;
            out.push(token);
        }
    }
    return out;
}

function parseSet(value) {
    var list = parseCsv(value);
    var map = {};
    for (var i = 0; i < list.length; i++) map[list[i]] = true;
    return map;
}

function normalizeGroupOrder(value) {
    var parts = parseCsv(value);
    var seen = {};
    var out = [];
    for (var i = 0; i < parts.length; i++) {
        var id = parts[i];
        if (groupCatalog[id] && !seen[id]) {
            seen[id] = true;
            out.push(id);
        }
    }
    for (var j = 0; j < defaultGroupOrder.length; j++) {
        if (!seen[defaultGroupOrder[j]]) out.push(defaultGroupOrder[j]);
    }
    return out;
}

function allGroups(orderValue, hiddenValue, ctx) {
    var order = normalizeGroupOrder(orderValue);
    var hidden = parseSet(hiddenValue);
    var out = [];
    for (var i = 0; i < order.length; i++) {
        var id = order[i];
        var base = groupCatalog[id];
        out.push({
            id: id,
            title: ctx ? I18n.t(ctx, base.titleKey) : base.fallback,
            icon: base.icon,
            hidden: hidden[id] === true
        });
    }
    return out;
}

function visibleGroups(orderValue, hiddenValue, ctx) {
    var list = allGroups(orderValue, hiddenValue, ctx).filter(function(item) { return !item.hidden; });
    if (list.length > 0) return list;
    var base = groupCatalog.home;
    return [{
        id: "home",
        title: ctx ? I18n.t(ctx, base.titleKey) : base.fallback,
        icon: base.icon,
        hidden: false
    }];
}

function isTileVisible(hiddenTilesValue, id) {
    return parseSet(hiddenTilesValue)[String(id || "")] !== true;
}

function toggleCsvToken(csvValue, token) {
    var list = parseCsv(csvValue);
    var idx = list.indexOf(token);
    if (idx >= 0) list.splice(idx, 1);
    else list.push(token);
    return list.join(",");
}

function moveGroupOrder(orderValue, id, delta) {
    var order = normalizeGroupOrder(orderValue);
    var idx = order.indexOf(id);
    if (idx < 0) return order.join(",");
    var next = idx + delta;
    if (next < 0 || next >= order.length) return order.join(",");
    var tmp = order[idx];
    order[idx] = order[next];
    order[next] = tmp;
    return order.join(",");
}

function tilesForCustomizer(hiddenTilesValue, ctx) {
    var hidden = parseSet(hiddenTilesValue);
    return tileCatalog.map(function(t) {
        return {
            id: t.id,
            title: ctx ? I18n.t(ctx, t.titleKey) : t.fallback,
            icon: t.icon,
            visible: hidden[t.id] !== true
        };
    });
}
