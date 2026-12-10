{
  lib,
  stdenv,
  fetchFromGitHub,
  pkg-config,
  python3,
  qt6,
  kdePackages,
  pipewire,
  versionCheckHook,
  src ? null,
}:

let
  pythonEnv = python3.withPackages (ps: [
    ps.psutil
    ps.pyside6
  ]);
in
stdenv.mkDerivation (finalAttrs: {
  pname = "the-island-of-linux";
  version = "1.1.3";

  src =
    if src != null then
      src
    else
      fetchFromGitHub {
        owner = "Efon845939";
        repo = "the-island-of-linux";
        tag = "v${finalAttrs.version}";
        hash = lib.fakeHash;
      };

  strictDeps = true;
  __structuredAttrs = true;

  nativeBuildInputs = [
    pkg-config
    python3
    qt6.qtbase
    qt6.wrapQtAppsHook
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

  buildPhase = ''
    runHook preBuild
    python3 build_native.py --python-bin "${pythonEnv}/bin/python3"
    runHook postBuild
  '';

  installPhase = ''
    runHook preInstall
    python3 install.py --prefix "$out" --python-bin "${pythonEnv}/bin/python3"
    runHook postInstall
  '';

  doInstallCheck = true;
  nativeInstallCheckInputs = [ versionCheckHook ];

  meta = {
    description = "Dynamic Island plasmoid, system safelock, and Wayland glass bridge for KDE Plasma 6";
    homepage = "https://github.com/Efon845939/the-island-of-linux";
    changelog = "https://github.com/Efon845939/the-island-of-linux/releases/tag/v${finalAttrs.version}";
    license = lib.licenses.gpl3Plus;
    mainProgram = "island-resource-guard";
    platforms = lib.platforms.linux;
  };
})
