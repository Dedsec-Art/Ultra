@echo off
REM ============================================================================
REM  Blu-ray-Menue in VLC oeffnen - MIT dem richtigen Java (BD-J)
REM
REM  Warum diese Datei noetig ist:
REM  Blu-ray-Java-Menues (BD-J) brauchen JAVA 8. VLC nimmt sonst das neueste
REM  Java im System (z.B. Java 17), das meldet "JVM usable: 0" -> schwarzes
REM  Bild ohne Menue. Diese Datei zwingt VLC, das installierte Java 8 zu
REM  benutzen, und oeffnet die Disc MIT Menue.
REM
REM  Anpassen, falls noetig:
REM   - LAUFWERK: Buchstabe deines Blu-ray-Laufwerks (Standard G)
REM   - JAVA8:    Pfad zum Java-8-JRE (Standard = das von MakeMKV genutzte)
REM ============================================================================

set "LAUFWERK=G"
set "JAVA8=C:\Program Files\Java\jre1.8.0_491"
set "VLC=C:\Program Files\VideoLAN\VLC\vlc.exe"

REM --- Falls das voreingestellte Java 8 fehlt: anderes gaengiges Java 8 suchen
if not exist "%JAVA8%\bin\server\jvm.dll" (
  for /d %%J in ("C:\Program Files\Java\jre1.8*" "C:\Program Files\Java\jdk1.8*\jre") do (
    if exist "%%~J\bin\server\jvm.dll" set "JAVA8=%%~J"
  )
)

if not exist "%JAVA8%\bin\server\jvm.dll" (
  echo [FEHLER] Kein Java 8 (64-bit) gefunden.
  echo          Bitte "Java 8 JRE 64-bit" installieren ^(z.B. Adoptium Temurin 8^)
  echo          oder den Pfad JAVA8 in dieser Datei anpassen.
  pause
  exit /b 1
)

if not exist "%VLC%" (
  echo [FEHLER] VLC nicht gefunden unter: %VLC%
  echo          Pfad VLC in dieser Datei anpassen.
  pause
  exit /b 1
)

REM --- Java 8 NUR fuer diesen VLC-Start erzwingen (aendert das System nicht)
set "JAVA_HOME=%JAVA8%"
set "BDJ_JAVA_HOME=%JAVA8%"

echo ============================================================
echo  Starte VLC mit dem Blu-ray-Menue ...
echo  Laufwerk : %LAUFWERK%:
echo  Java 8   : %JAVA8%
echo ============================================================
echo.
echo  WICHTIG:
echo   - Ultra darf die Disc gerade NICHT scannen/rippen.
echo   - Nach dem Start 30-60 Sekunden schwarz ist NORMAL (Java-Menue bootet).
echo   - Zum Reihenfolge-Anlernen: in Ultra "Echte Playlist ueber VLC MITLESEN"
echo     starten, dann hier im Menue die Folgen nacheinander anklicken.
echo.

start "" "%VLC%" --no-one-instance "bluray:///%LAUFWERK%:/"
exit /b 0
