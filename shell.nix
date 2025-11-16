{ pkgs ? import <nixpkgs> {} }:

pkgs.mkShell {
  buildInputs = [
    pkgs.python312
    pkgs.python312Packages.numpy
    pkgs.python312Packages.pandas
    pkgs.python312Packages.virtualenv
  ];

  # Make Python ignore global site-packages
  PYTHONNOUSERSITE = "1";

  # Helpful environment variables for debugging Python paths
  shellHook = ''
    echo "Using Python: $(which python3)"
    echo "Python version:"
    python3 --version
    echo "Installed packages:"
    python3 -c "import numpy, pandas; print('numpy:', numpy.__file__); print('pandas:', pandas.__file__)"
  '';
}

