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
          the-island-of-linux = pkgs.callPackage ./nix/package.nix { src = self; };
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
            environment.systemPackages = [
              cfg.package
              pkgs.pipewire
              pkgs.qt6.qtmultimedia
              pkgs.iproute2
              pkgs.xdg-utils
              pkgs.wl-clipboard
            ];
            environment.pathsToLink = [ "/share/plasma" ];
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
