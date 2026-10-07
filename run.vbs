Set objShell = CreateObject("WScript.Shell")
strPath = objShell.CurrentDirectory

' Chercher l'executable pythonw dans venv d'abord
strPythonW = strPath & "\venv\Scripts\pythonw.exe"
Set fso = CreateObject("Scripting.FileSystemObject")

If fso.FileExists(strPythonW) Then
    objShell.Run """" & strPythonW & """ """ & strPath & "\main.py""", 0, False
Else
    ' Sinon utiliser le pythonw global
    objShell.Run "pythonw """ & strPath & "\main.py""", 0, False
End If
