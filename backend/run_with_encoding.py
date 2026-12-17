#!/usr/bin/env python
# -*- coding: utf-8 -*-
import os
import sys

# Set UTF-8 environment variables
os.environ['PYTHONIOENCODING'] = 'utf-8'
os.environ['PYTHONUTF8'] = '1'
os.environ['LANG'] = 'en_US.UTF-8'
os.environ['LC_ALL'] = 'en_US.UTF-8'

# ONNX Runtime environment variables
os.environ['ORT_LOGGING_LEVEL'] = '3'  # WARNING level

print("Environment variables set:")
print(f"PYTHONIOENCODING: {os.environ.get('PYTHONIOENCODING')}")
print(f"PYTHONUTF8: {os.environ.get('PYTHONUTF8')}")
print(f"LANG: {os.environ.get('LANG')}")
print(f"LC_ALL: {os.environ.get('LC_ALL')}")
print(f"ORT_LOGGING_LEVEL: {os.environ.get('ORT_LOGGING_LEVEL')}")

# Re-check default encoding
import locale
print(f"\nEncoding check:")
print(f"Default encoding: {sys.getdefaultencoding()}")
print(f"Filesystem encoding: {sys.getfilesystemencoding()}")
print(f"Locale: {locale.getpreferredencoding()}")

# Run app.py
print("\n=== Running app.py ===")
import app