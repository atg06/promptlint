"""``python -m promptlint.lsp`` entry point (OZ-031)."""
import sys

from .server import main

if __name__ == "__main__":
    sys.exit(main())
