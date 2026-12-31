#!/usr/bin/env python3
"""Entry point: python3 plugins/creo-seo/scripts/creo_seo.py <group> <command> [options]."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from creo_seo.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
