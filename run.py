"""Run without installing: python run.py export-recap --quest-id 120000001."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))
from wuwa_story.cli import main

if __name__ == '__main__':
    main()
