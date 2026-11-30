Set objShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
strPath = fso.GetParentFolderName(WScript.ScriptFullName)

' Chercher l'executable pythonw dans venv d'abord
strPythonW = strPath & "\.venv\Scripts\pythonw.exe"
If Not fso.FileExists(strPythonW) Then strPythonW = strPath & "\venv\Scripts\pythonw.exe"
Set fso = CreateObject("Scripting.FileSystemObject")

If fso.FileExists(strPythonW) Then
    objShell.Run """" & strPythonW & """ """ & strPath & "\main.py""", 0, False
Else
    ' Sinon utiliser le pythonw global
    objShell.Run "pythonw """ & strPath & "\main.py""", 0, False
End If
