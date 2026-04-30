#!/usr/bin/env python3
"""
Запуск игры "Переводной Дурак"
==============================

Использование:
    python play.py

Или:
    python -m perevodnoy_durak.main
"""

import sys
import os

# Добавляем текущую директорию в путь для импорта
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from perevodnoy_durak.main import main

if __name__ == "__main__":
    main()