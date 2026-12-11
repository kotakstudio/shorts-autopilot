"""Allow `python -m shorts_autopilot` (useful when Windows blocks the autopilot.exe launcher)."""
import sys

from .cli import main

sys.exit(main())
