{
  description = "Python code intelligence for CodeGraphContext";

  nixConfig = {
    extra-substituters = [ "https://devenv.cachix.org" ];
    extra-trusted-public-keys = [
      "devenv.cachix.org-1:w1cLUi8dv3hnoSPGAuibQv+f9TZLr6cv/Hm9XgU50cw="
    ];
  };

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  inputs.devenv = {
    url = "github:cachix/devenv/v2.4.0";
    inputs.nixpkgs.follows = "nixpkgs";
  };
  inputs.serena = {
    url = "github:oraios/serena/6e5c3776d4e67befaab7c290bc29b0279c98d1ed";
    inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs =
    { nixpkgs, devenv, ... }@inputs:
    let
      forSystems = nixpkgs.lib.genAttrs [
        "x86_64-linux"
        "aarch64-linux"
        "aarch64-darwin"
      ];
    in
    {
      devShells = forSystems (system: {
        default = devenv.lib.mkShell {
          inherit inputs;
          pkgs = nixpkgs.legacyPackages.${system};
          modules = [ ./devenv.nix ];
        };
      });

      formatter = forSystems (system: nixpkgs.legacyPackages.${system}.nixfmt);
    };
}
