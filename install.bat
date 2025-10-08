@echo off
echo Setting up virtual environment and installing dependencies...
python -m venv .venv 
call .venv\Scripts\activate.bat
echo Installing packages...
pip install -e . 
echo Creating GUI shortcut...
python create_gui_shortcut.py
echo Done.
pause