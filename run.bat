@echo off
setlocal
echo Starting InstaLingo Application...
echo.

echo Starting Flask backend server...
start "InstaLingo Backend" /D "%~dp0Backend" cmd /k "python app.py"

echo.
echo Starting React frontend...
start "InstaLingo Frontend" /D "%~dp0Fortend" cmd /k "if exist node_modules (npm start) else (npm install && npm start)"

echo.
echo Starting InstaLingo...
echo Backend: http://localhost:5000
echo Frontend: http://localhost:3000
echo.
echo The React development server should open the frontend in your browser.
echo If it does not, visit http://localhost:3000 after the frontend terminal reports it is ready.
endlocal