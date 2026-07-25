Option Explicit
' Sichtbarer Produktstarter fuer Ultra.
Dim ws, fso, baseDir, pythonw, entry
Set ws = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
baseDir = Left(WScript.ScriptFullName, InStrRev(WScript.ScriptFullName, "\"))
pythonw = baseDir & ".venv\Scripts\pythonw.exe"
entry = baseDir & "ripper_py\ripper.py"

If Not fso.FileExists(pythonw) Then
    MsgBox "Die isolierte Umgebung fehlt. Bitte zuerst 'Ultra setup.bat' ausfuehren.", 16, "Ultra"
    WScript.Quit 1
End If

ws.CurrentDirectory = baseDir
ws.Run Chr(34) & pythonw & Chr(34) & " " & Chr(34) & entry & Chr(34), 0, False
