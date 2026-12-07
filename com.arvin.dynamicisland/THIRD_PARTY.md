# Upstream and Linux adaptation

Ported portions are Copyright (C) 2026 Vorssaint, GPL-3.0-or-later.
Source: https://github.com/vorssaint/vorssaint-utils
Pinned upstream commit: a5da7633e09d0ebbf5b5607c0434ded28a239469.

VorssaintMotion.js and VorssaintMotion.qml translate NotchMotion, NotchMotionTimeline, and NotchGlassFade in Sources/Vorssaint/Services/Notch/NotchSupport.swift.
IslandHub.qml adapts the tile geometry, spacing, opacity, and colors in Sources/Vorssaint/UI/Notch/NotchSectionsView.swift.
IslandStyle.js collects the surface tokens of PanelSurface (Sources/Vorssaint/UI/Theme.swift) and NotchControlSurface / NotchButtonStyle (NotchComponents.swift): translucent control fill with a hairline, disabled opacity, the lit top rim, and tile radii, recoloured for the Doom palette.
GlassSurface.qml adapts the shade(openness:) formula in NotchComponents.swift. On Linux its behind-window material is implemented by KWindowEffects rather than NSVisualEffectView or Apple's proprietary glassEffect.
SoundView.qml and VolumeColumn.qml adapt the desk/fader organization in NotchMixerView.swift, replacing AppVolumeMixer/CoreAudio with KDE's PulseAudio/PipeWire models.

This is an unofficial Linux adaptation named Efon Dynamic Island, not an official Vorssaint build. Its icons are separately authored SVG paths; Apple SF Symbols and upstream branding are not redistributed as the app's identity.
Original project files retained from the previous Efon/Antigravity version are included with their original authorship.
