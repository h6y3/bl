"""bl: a small in-repo backlog with RICE scoring, work classes and grooming helpers."""

import sys

if sys.version_info < (3, 11):
    raise SystemExit("bl needs Python 3.11 or newer (found %d.%d)" % sys.version_info[:2])

__version__ = "0.10.0"
SUPPORTED_SCHEMA = 1
