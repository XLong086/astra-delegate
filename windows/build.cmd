@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "FX=%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319"
if not exist "%FX%\csc.exe" set "FX=%SystemRoot%\Microsoft.NET\Framework\v4.0.30319"
if not exist "%FX%\WPF\PresentationFramework.dll" goto missing
if not exist "build\" mkdir "build" || goto failed
"%FX%\csc.exe" /nologo /codepage:65001 /target:exe /r:System.Drawing.dll /out:build\MakeIcon.exe MakeIcon.cs || goto failed
build\MakeIcon.exe build\Rainbell.ico || goto failed
"%FX%\csc.exe" /nologo /codepage:65001 /optimize+ /debug- /target:winexe /platform:anycpu ^
 /r:"%FX%\WPF\PresentationCore.dll" /r:"%FX%\WPF\PresentationFramework.dll" ^
 /r:"%FX%\WPF\WindowsBase.dll" /r:"%FX%\System.Xaml.dll" /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll ^
 /win32icon:build\Rainbell.ico /win32manifest:app.manifest /out:build\Rainbell.exe ^
 Board.cs Panel.cs Island.cs Checks.cs || goto failed
start "" /wait "build\Rainbell.exe" --self-test
if errorlevel 1 goto failed
echo PASS build\Rainbell.exe
popd
exit /b 0

:missing
echo Install .NET Framework 4.8 with WPF to build Rainbell.
:failed
echo Rainbell build or self-test failed.
popd
exit /b 1
