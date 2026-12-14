@echo off
setlocal
set "PATH=C:\Apache24\bin;%PATH%"
for /f "usebackq delims=" %%i in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSDIR=%%i"
if not defined VSDIR exit /b 1
call "%VSDIR%\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1
set "opts=/nologo /MD /W3 /guard:cf /GS /Zi /D_CRT_SECURE_NO_WARNINGS /D_WIN32_WINNT=0x0A00 /DNTDDI_VERSION=0x0A000006 /I C:\Apache24\include"
set "libs=/LIBPATH:C:\Apache24\lib libhttpd.lib libapr-1.lib libaprutil-1.lib libcrypto.lib ws2_32.lib"
if /i "%1"=="Debug" (set "opt=/Od /Ob0 /D_DEBUG /RTC1") else (set "opt=/O2 /DNDEBUG")
if not exist dist\%1 mkdir dist\%1
set "rcflag="
if /i "%1"=="Debug" set "rcflag=/d _DEBUG"
rc /nologo %rcflag% /fo version.res windows\mod_ja4.rc || exit /b 1
cl %opts% %opt% /LD /DAP_DECLARE_EXPORT /Fd:compile-%1.pdb mod_ja4.c version.res /link /DLL /SUBSYSTEM:WINDOWS,10.00 /OSVERSION:10.0 /INCREMENTAL:NO /DYNAMICBASE /NXCOMPAT /guard:cf /DEBUG:FULL /PDB:dist\%1\mod_ja4.pdb /PDBALTPATH:mod_ja4.pdb /OUT:dist\%1\mod_ja4.so /IMPLIB:mod_ja4.lib %libs% || exit /b 1
dumpbin /headers dist\%1\mod_ja4.so | findstr /i "machine subsystem version"
dumpbin /dependents dist\%1\mod_ja4.so
copy /y dist\%1\mod_ja4.so mod_ja4.so || exit /b 1
cl %opts% %opt% test\unit\test_ja4_unit.c /link /OUT:test_ja4_unit.exe %libs% || exit /b 1
test_ja4_unit.exe || exit /b 1
if /i "%1"=="Release" (
  cl %opts% /O2 /DAP_DECLARE_EXPORT test\unit\windows_timing.c /link /OUT:timing.exe %libs% || exit /b 1
  timing.exe || exit /b 1
)
cd test
python -m pytest -q modules/ja4/ || exit /b 1
