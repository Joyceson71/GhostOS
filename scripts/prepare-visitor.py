#!/usr/bin/env python3
"""Compatibility entry point for the current Luna boot artwork generator."""
from pathlib import Path
import runpy

runpy.run_path(str(Path(__file__).with_name("generate-grub-artwork.py")), run_name="__main__")
