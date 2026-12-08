{
  description = "The Island of Linux - Dynamic Island for KDE Plasma 6 (Wayland)";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs = { self, nixpkgs }:
    let
      supportedSystems = [ "x86_64-linux" "aarch64-linux" ];
      forAllSystems = f: nixpkgs.lib.genAttrs supportedSystems (system: f (import nixpkgs { inherit system; }));
    in
    {
      packages = forAllSystems (pkgs:
        let
          pythonEnv = pkgs.python3.withPackages (ps: [
            ps.psutil
            ps.pyside6
          ]);

          the-island-of-linux = pkgs.stdenv.mkDerivation {
            pname = "the-island-of-linux";
            version = "1.1.0";
            src = self;

            nativeBuildInputs = [
              pkgs.pkg-config
              pkgs.makeWrapper
              pkgs.qt6.qtbase
              pythonEnv
            ];

            buildInputs = [
              pkgs.qt6.qtbase
              pkgs.qt6.qtdeclarative
              pkgs.qt6.qtmultimedia
              pkgs.kdePackages.kwindowsystem
              pkgs.kdePackages.libkscreen
              pkgs.kdePackages.kcmutils
              pkgs.pipewire
            ];

            dontWrapQtApps = true;

            buildPhase = ''
              runHook preBuild

              NATIVE_DIR="com.arvin.dynamicisland/contents/ui/native"
              MOC_BIN="$(command -v moc || echo "${pkgs.qt6.qtbase}/libexec/moc")"

              QT_CFLAGS="$(pkg-config --cflags Qt6Core Qt6Gui Qt6Qml Qt6Network Qt6Widgets Qt6DBus)"
              KF_CFLAGS="-I${pkgs.kdePackages.kwindowsystem.dev}/include/KF6/KWindowSystem -I${pkgs.kdePackages.libkscreen.dev}/include/KF6/KScreen"
              INC_FLAGS="$QT_CFLAGS $KF_CFLAGS"
              LIB_FLAGS="-lstdc++ $(pkg-config --libs Qt6Qml Qt6Gui Qt6Core Qt6DBus) -lKF6WindowSystem -lKF6ScreenDpms"

              "$MOC_BIN" $INC_FLAGS "$NATIVE_DIR/plugin.cpp" -o "$NATIVE_DIR/plugin.moc"
              for hdr in archive power indicators launcher tools webpreview; do
                "$MOC_BIN" $INC_FLAGS "$NATIVE_DIR/$hdr.h" -o "$NATIVE_DIR/$hdr.moc"
              done

              $CXX -x c++ -std=c++20 -fPIC -shared -O2 -Wall -Wextra -Werror=return-type \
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

              sed "s|@RESOURCE_GUARD_PY@|$out/share/plasma/plasmoids/com.arvin.dynamicisland/contents/code/resource_guard.py|g" \
                systemd/island-resource-guard.service.in \
                | sed "s|^ExecStart=/usr/bin/python3 |ExecStart=${pythonEnv}/bin/python3 |" \
                > "$out/lib/systemd/user/island-resource-guard.service"

              runHook postInstall
            '';

            meta = with pkgs.lib; {
              description = "Dynamic Island plasmoid, system safelock, and Wayland glass bridge for KDE Plasma 6";
              homepage = "https://github.com/Efon845939/the-island-of-linux";
              license = licenses.gpl3Plus;
              platforms = platforms.linux;
            };
          };
        in
        {
          default = the-island-of-linux;
          the-island-of-linux = the-island-of-linux;
        });

      devShells = forAllSystems (pkgs: {
        default = pkgs.mkShell {
          packages = with pkgs; [
            gcc
            pkg-config
            qt6.qtbase
            qt6.qtdeclarative
            qt6.qtmultimedia
            kdePackages.kwindowsystem
            kdePackages.libkscreen
            kdePackages.kcmutils
            pipewire
            (python3.withPackages (ps: [ ps.psutil ps.pyside6 ]))
          ];
        };
      });

      nixosModules.default = { config, lib, pkgs, ... }:
        let
          cfg = config.services.the-island-of-linux;
          pkg = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
        in
        {
          options.services.the-island-of-linux = {
            enable = lib.mkEnableOption "The Island of Linux KDE Plasma 6 plasmoid";
            enableResourceGuard = lib.mkOption {
              type = lib.types.bool;
              default = true;
              description = "Enable the island-resource-guard systemd user service.";
            };
            package = lib.mkOption {
              type = lib.types.package;
              default = pkg;
              description = "The the-island-of-linux package to install.";
            };
          };

          config = lib.mkIf cfg.enable {
            environment.systemPackages = [ cfg.package pkgs.pipewire pkgs.qt6.qtmultimedia ];
            systemd.user.services.island-resource-guard = lib.mkIf cfg.enableResourceGuard {
              description = "The Island of Linux Resource Safelock";
              wantedBy = [ "graphical-session.target" ];
              partOf = [ "graphical-session.target" ];
              serviceConfig = {
                ExecStart = "${cfg.package}/bin/island-resource-guard";
                Restart = "on-failure";
                RestartSec = 3;
              };
            };
          };
        };

      homeManagerModules.default = { config, lib, pkgs, ... }:
        let
          cfg = config.programs.the-island-of-linux;
          pkg = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
        in
        {
          options.programs.the-island-of-linux = {
            enable = lib.mkEnableOption "The Island of Linux KDE Plasma 6 plasmoid";
            enableResourceGuard = lib.mkOption {
              type = lib.types.bool;
              default = true;
              description = "Enable the island-resource-guard systemd user service.";
            };
            package = lib.mkOption {
              type = lib.types.package;
              default = pkg;
              description = "The the-island-of-linux package to install.";
            };
          };

          config = lib.mkIf cfg.enable {
            home.packages = [ cfg.package ];
            xdg.dataFile."plasma/plasmoids/com.arvin.dynamicisland".source =
              "${cfg.package}/share/plasma/plasmoids/com.arvin.dynamicisland";
            systemd.user.services.island-resource-guard = lib.mkIf cfg.enableResourceGuard {
              Unit = {
                Description = "The Island of Linux Resource Safelock";
                PartOf = [ "graphical-session.target" ];
              };
              Service = {
                ExecStart = "${cfg.package}/bin/island-resource-guard";
                Restart = "on-failure";
                RestartSec = 3;
              };
              Install.WantedBy = [ "graphical-session.target" ];
            };
          };
        };
    };
}
