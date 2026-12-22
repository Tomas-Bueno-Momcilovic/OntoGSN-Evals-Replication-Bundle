#!/usr/bin/env python3
"""hub.py: the hub's command line.

    python hub.py process [NAME]
    python hub.py --root <the folder of a world> run new|load|play|status ...

The commands are in app/cli.py.
"""

from app.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
