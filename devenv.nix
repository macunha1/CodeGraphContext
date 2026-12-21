{
  config,
  inputs,
  lib,
  pkgs,
  ...
}:
let
  serena = inputs.serena.packages.${pkgs.stdenv.hostPlatform.system}.serena-env;
  serenaConfig = (pkgs.formats.yaml { }).generate "serena-config.yml" {
    projects = [ ];
    trusted_project_path_patterns = [ ];
    agent_interface = "REPL";
    included_apis = [ "lsp" ];
    excluded_apis = [
      "shell"
      "mem"
      "fs"
    ];
    web_dashboard = false;
    web_dashboard_open_on_launch = false;
    gui_log_window = false;
    ls_specific_settings.python.ls_path = "${config.languages.python.lsp.package}/bin/pyright-langserver";
  };

  # Keep the server's interpreter separate from the one Pyright inspects.
  projectPython = ''
    export VIRTUAL_ENV="$UV_PROJECT_ENVIRONMENT"
    export PATH="$VIRTUAL_ENV/bin:$PATH"
    unset PYTHONHOME PYTHONPATH NIX_PYTHONPATH
  '';
  startSerena = pkgs.writeShellScript "start-serena" ''
    ${projectPython}
    export SERENA_HOME="$DEVENV_STATE/serena"
    export SERENA_USAGE_REPORTING=false
    unset SERENA_CONFIG_FILE SERENA_LANGUAGE_SERVERS
    exec ${serena}/bin/serena start-mcp-server --project-from-cwd --context ide "$@"
  '';
  startCgc = pkgs.writeShellScript "start-cgc" ''
    ${projectPython}
    ${lib.optionalString pkgs.stdenv.hostPlatform.isLinux ''
      export LD_LIBRARY_PATH="${
        lib.makeLibraryPath [ pkgs.stdenv.cc.cc.lib ]
      }''${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    ''}
    ${lib.optionalString pkgs.stdenv.hostPlatform.isDarwin ''
      # The FalkorDB Lite wheel needs CoreFoundation in the Python process.
      export DYLD_INSERT_LIBRARIES=/System/Library/Frameworks/CoreFoundation.framework/Versions/A/CoreFoundation
    ''}
    exec "$VIRTUAL_ENV/bin/python" "$VIRTUAL_ENV/bin/cgc" mcp start "$@"
  '';
in
{
  dotenv.enable = false;
  languages.python = {
    enable = true;
    package = pkgs.python314;
    uv.enable = true;
    lsp.package = pkgs.pyright;
  };
  packages = [
    pkgs.nixfmt
    pkgs.ruff
  ];

  scripts.serena-mcp = {
    description = "Start Serena with the pinned Python language server";
    exec = ''
      set -e
      cd "$DEVENV_ROOT"
      devenv-flake-tasks run serena:prepare >&2
      exec ${startSerena} "$@"
    '';
  };

  scripts.cgc-mcp = {
    description = "Start the checkout's CodeGraphContext MCP server";
    exec = ''
      set -e
      cd "$DEVENV_ROOT"
      devenv-flake-tasks run cgc:prepare >&2
      exec ${startCgc} "$@"
    '';
  };

  tasks = {
    "cgc:prepare" = {
      description = "Install the checkout and locked dependencies in devenv state";
      wantedBy = [ ];
      exec = "uv sync --locked --python ${config.languages.python.package}/bin/python";
    };

    "serena:prepare" = {
      description = "Provide Pyright with the project's Python environment";
      wantedBy = [ ];
      after = [ "cgc:prepare" ];
      exec = ''
        install -Dm600 ${serenaConfig} "$DEVENV_STATE/serena/serena_config.yml"
      '';
    };

    "intelligence:lint" = {
      wantedBy = [ ];
      exec = ''
        set -e
        nixfmt --check flake.nix devenv.nix
        ruff check .serena/check.py
        ruff format --check .serena/check.py
      '';
    };

    "serena:check" = {
      description = "Resolve a Python declaration and its cross-file references over MCP";
      after = [ "serena:prepare" ];
      wantedBy = [ ];
      exec = "${serena}/bin/python -I .serena/check.py serena ${startSerena}";
    };

    "cgc:check" = {
      description = "Index a disposable copy and query callers over MCP";
      after = [ "cgc:prepare" ];
      wantedBy = [ ];
      exec = "${serena}/bin/python -I .serena/check.py cgc ${startCgc}";
    };

    "intelligence:ci" = {
      description = "Validate both code intelligence servers";
      after = [
        "intelligence:lint"
        "serena:check"
        "cgc:check"
      ];
      wantedBy = [ "devenv:enterTest" ];
      before = [ "devenv:enterTest" ];
      exec = ''uv pip check --python "$UV_PROJECT_ENVIRONMENT/bin/python"'';
    };
  };
}
