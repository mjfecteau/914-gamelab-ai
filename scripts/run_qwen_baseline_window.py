"""Explicit owner-operated entry point; --execute needs terminal sudo authentication."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from gamelab.qwen_window import main
if __name__=='__main__':main()
