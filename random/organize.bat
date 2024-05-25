::========================================
::=       ======  =====  ====  ==  ====  =
::=  ====  ====    ====  ====  ==  ====  =
::=  ====  ===  ==  ===  ====  ==  ====  =
::=  ===   ==  ====  ==  ====  ==  ====  =
::=      ====  ====  ==   ==   ==        =
::=  ====  ==        ===  ==  ===  ====  =
::=  ====  ==  ====  ===  ==  ===  ====  =
::=  ====  ==  ====  ====    ====  ====  =
::=  ====  ==  ====  =====  =====  ====  =
::========================================
::
:: Script Name  : organize.bat
:: Author       : Ronan Allen
:: Date         : 13/07/2023
:: Description  : This script organizes files in the current directory
::                by moving each file into a new directory named after
::                the file (without its extension). The script skips any
::                files named "organize".
::
::========================================


@echo off
for %%i in (*) do (
 if not "%%~ni" == "organize" (
  md "%%~ni" && move "%%~i" "%%~ni"
 )
)
