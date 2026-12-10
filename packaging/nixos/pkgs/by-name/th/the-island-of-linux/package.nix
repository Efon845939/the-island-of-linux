{
  lib,
  stdenv,
  fetchFromGitHub,
  pkg-config,
  makeWrapper,
  python3,
  qt6,
  kdePackages,
  pipewire,
  nix-update-script,
}:

let
  pythonEnv = python3.withPackages (ps: [
    ps.psutil
    ps.pyside6
  ]);
in
stdenv.mkDerivation (finalAttrs: {
  pname = "the-island-of-linux";
  version = "1.1.2";

  src = fetchFromGitHub {
    owner = "Efon845939";
    repo = "the-island-of-linux";
    tag = "v${finalAttrs.version}";
    hash = lib.fakeHash;
  };

  strictDeps = true;
  __structuredAttrs = true;

  nativeBuildInputs = [
    pkg-config
    makeWrapper
    qt6.qtbase
  ];

  buildInputs = [
    qt6.qtbase
    qt6.qtdeclarative
    qt6.qtmultimedia
    kdePackages.kwindowsystem
    kdePackages.libkscreen
    kdePackages.kcmutils
    pipewire
    pythonEnv
  ];

  dontWrapQtApps = true;

  buildPhase = ''
    runHook preBuild

    NATIVE_DIR="com.arvin.dynamicisland/contents/ui/native"
    MOC_BIN="$(command -v moc || true)"
    for cand in \
      "${lib.getDev qt6.qtbase}/libexec/moc" \
      "${qt6.qtbase}/libexec/moc" \
      "${lib.getLib qt6.qtbase}/libexec/moc"
    do
      if [ -z "$MOC_BIN" ] && [ -x "$cand" ]; then
        MOC_BIN="$cand"
      fi
    done
    if [ -z "$MOC_BIN" ]; then
      echo "Could not locate Qt6 moc executable" >&2
      exit 1
    fi

    QT_CFLAGS="$(pkg-config --cflags Qt6Core Qt6Gui Qt6Qml Qt6Network Qt6Widgets Qt6DBus)"
    KF_CFLAGS="-I${lib.getDev kdePackages.kwindowsystem}/include/KF6/KWindowSystem -I${lib.getDev kdePackages.libkscreen}/include/KF6/KScreen"
    INC_FLAGS="$QT_CFLAGS $KF_CFLAGS"
    LIB_FLAGS="-lstdc++ $(pkg-config --libs Qt6Qml Qt6Gui Qt6Core Qt6DBus) -lKF6WindowSystem -lKF6ScreenDpms"

    "$MOC_BIN" $INC_FLAGS "$NATIVE_DIR/plugin.cpp" -o "$NATIVE_DIR/plugin.moc"
    for hdr in archive power indicators launcher tools webpreview; do
      "$MOC_BIN" $INC_FLAGS "$NATIVE_DIR/$hdr.h" -o "$NATIVE_DIR/$hdr.moc"
    done

    $CXX -x c++ -std=c++20 -fPIC -shared -O2 -Wall -Wextra -Werror=return-type \
      -DISLAND_PYTHON_BIN='"${pythonEnv}/bin/python3"' \
      $INC_FLAGS \
      "$NATIVE_DIR/plugin.cpp" -o "$NATIVE_DIR/libislandglass.so" \
      $LIB_FLAGS -Wl,-z,relro,-z,now

    runHook postBuild
  '';

  installPhase = ''
    runHook preInstall

    mkdir -p "$out/share/plasma/plasmoids/com.arvin.dynamicisland"
    cp -r com.arvin.dynamicisland/* "$out/share/plasma/plasmoids/com.arvin.dynamicisland/"
    rm -f "$out/share/plasma/plasmoids/com.arvin.dynamicisland/contents/ui/native/"*.moc
    find "$out/share/plasma/plasmoids/com.arvin.dynamicisland" -name "__pycache__" -prune -exec rm -rf {} +
    chmod 755 "$out/share/plasma/plasmoids/com.arvin.dynamicisland/contents/ui/native/libislandglass.so"

    mkdir -p "$out/bin" "$out/lib/systemd/user"
    makeWrapper "${pythonEnv}/bin/python3" "$out/bin/island-resource-guard" \
      --add-flags "$out/share/plasma/plasmoids/com.arvin.dynamicisland/contents/code/resource_guard.py"

    substitute systemd/island-resource-guard.service.in \
      "$out/lib/systemd/user/island-resource-guard.service" \
      --replace-fail "@RESOURCE_GUARD_PY@" "$out/share/plasma/plasmoids/com.arvin.dynamicisland/contents/code/resource_guard.py" \
      --replace-fail "/usr/bin/python3" "${pythonEnv}/bin/python3"

    runHook postInstall
  '';

  passthru.updateScript = nix-update-script { };

  meta = {
    description = "Dynamic Island plasmoid, system safelock, and Wayland glass bridge for KDE Plasma 6";
    homepage = "https://github.com/Efon845939/the-island-of-linux";
    changelog = "https://github.com/Efon845939/the-island-of-linux/releases/tag/v${finalAttrs.version}";
    license = lib.licenses.gpl3Plus;
    # maintainers = with lib.maintainers; [ <your-nixpkgs-handle> ];
    mainProgram = "island-resource-guard";
    platforms = lib.platforms.linux;
  };
})
