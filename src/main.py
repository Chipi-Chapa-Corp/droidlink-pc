#!/usr/bin/env python3

import sys

from .components import DroidlinkApplication


def main():
    app = DroidlinkApplication()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
