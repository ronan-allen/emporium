@echo off
setlocal enabledelayedexpansion

rem Loop through all .srt files in the current directory
for %%F in (*.srt) do (
    rem Get the name of the .srt file (excluding the extension)
    set "srtFile=%%~nF"

    rem Check if there is a subdirectory with the same name
    if exist "!srtFile!" (
        rem Move the .srt file to the subdirectory
        move "%%F" "!srtFile!"
        echo Moved "%%F" to "!srtFile!\"
    ) else (
        echo Subdirectory "!srtFile!\" not found for "%%F"
    )
)

pause
