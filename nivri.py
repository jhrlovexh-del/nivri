"""Usage: python -I nivri.py demo"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nivri.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
