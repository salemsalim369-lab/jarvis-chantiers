@echo off
rem ============================================================
rem  JARVIS CHANTIERS : double-clique sur ce fichier. C'est tout.
rem  Premiere fois : il installe tout (5 a 15 minutes).
rem  Ensuite : il ouvre directement Jarvis dans ton navigateur.
rem  La fenetre reste ouverte si quelque chose ne marche pas.
rem ============================================================
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Jarvis Chantiers
echo.
echo  === Jarvis Chantiers ===
echo.

if exist ".venv\Scripts\python.exe" goto installer_paquets

rem --- 1. Trouver Python (versions 3.11 a 3.13) ---
set "PYTHON="
for %%V in (3.12 3.13 3.11) do (
  if not defined PYTHON (
    py -%%V --version >nul 2>nul && set "PYTHON=py -%%V"
  )
)
if not defined PYTHON (
  echo  Python n'est pas installe sur cet ordinateur.
  echo  Je t'ouvre la page de telechargement : installe Python 3.12,
  echo  coche "Add python.exe to PATH", puis double-clique de nouveau sur Jarvis.bat.
  start "" "https://www.python.org/downloads/"
  goto fin_erreur
)
echo  Creation de l'espace Jarvis...
%PYTHON% -m venv .venv
if errorlevel 1 goto erreur

:installer_paquets
if exist ".venv\installation-terminee.txt" goto lancer
echo  Installation des composants (premiere fois seulement, patiente)...
".venv\Scripts\python.exe" -m pip install --upgrade pip >> installation.log 2>&1
".venv\Scripts\python.exe" -m pip install -r requirements.txt >> installation.log 2>&1
if errorlevel 1 goto erreur
echo ok> ".venv\installation-terminee.txt"
echo  Installation terminee.

:lancer
echo  Jarvis s'ouvre dans ton navigateur. Ne ferme pas cette fenetre tant que tu l'utilises.
echo  (Pour arreter Jarvis : ferme cette fenetre.)
echo.
".venv\Scripts\python.exe" -m jarvis_chantiers interface
if errorlevel 1 goto erreur
goto fin

:erreur
echo.
echo  ******************************************************
echo   Quelque chose n'a pas marche. Rien n'est perdu.
echo   Regarde le message ci-dessus ou le fichier installation.log,
echo   puis double-clique de nouveau sur Jarvis.bat.
echo  ******************************************************
:fin_erreur
echo.
pause
exit /b 1

:fin
endlocal
