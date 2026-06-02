@echo off
title Instalador Parqueadero

echo ================================
echo INSTALANDO DEPENDENCIAS...
echo ================================

pip install Flask
pip install flask-cors
pip install mysql-connector-python
pip install opencv-python
pip install pytesseract
pip install requests

echo.
echo ================================
echo INSTALACION COMPLETADA
echo ================================

pause