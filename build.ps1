$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
& g++ -std=c++17 -O3 -static -static-libgcc -static-libstdc++ -shared solver.cpp -o assets\solver.dll
if ($LASTEXITCODE -ne 0) { throw "Native solver build failed" }
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --windowed --onedir --name Portau --distpath dist/v1.4 --icon assets/portau.ico --add-data "assets;assets" --add-data "frames.json;." --exclude-module tkinter app.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
Copy-Item -LiteralPath README.md,REPORT.md -Destination dist\v1.4\Portau
Compress-Archive -Path dist\v1.4\Portau -DestinationPath dist\Portau-1.4-Windows-x64.zip -Force

