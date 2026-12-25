@echo off
rem Builds SnapKeys.exe with the C# compiler included in Windows (.NET Framework 4).
setlocal
cd /d "%~dp0"

set "CSC="
for %%D in (FrameworkArm64 Framework64 Framework) do (
  if not defined CSC if exist "%WINDIR%\Microsoft.NET\%%D\v4.0.30319\csc.exe" set "CSC=%WINDIR%\Microsoft.NET\%%D\v4.0.30319\csc.exe"
)
if not defined CSC (
  echo Could not find csc.exe. .NET Framework 4 is required.
  exit /b 1
)

"%CSC%" /nologo /target:winexe /platform:anycpu /optimize+ /warn:4 ^
  /win32manifest:src\app.manifest ^
  /r:System.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll ^
  /out:SnapKeys.exe src\SnapKeys.cs
if errorlevel 1 (
  echo Build failed. If SnapKeys is running, exit it from the tray icon and try again.
  exit /b 1
)
echo Built "%~dp0SnapKeys.exe"
