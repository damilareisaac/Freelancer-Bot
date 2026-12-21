import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from freelancer_bot.cli.check_api import main

if __name__ == "__main__":
    sys.exit(main())
