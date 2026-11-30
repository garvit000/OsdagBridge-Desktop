Set objShell = CreateObject("Wscript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
root = fso.GetParentFolderName(WScript.ScriptFullName)

cmd = "cmd /c ""set PATH=" & root & "\Library\bin;" & root & "\Library\mingw-w64\bin;" & root & "\Library\usr\bin;" & root & "\DLLs;" & root & "\Scripts;%PATH% && """ & root & "\Scripts\osdagbridge.exe"""""

exitCode = objShell.Run(cmd, 0, True)

If exitCode <> 0 And exitCode <> -1073741510 Then
    localAppData = objShell.ExpandEnvironmentStrings("%LOCALAPPDATA%")
    logDir = localAppData & "\OsdagBridge\logs"
    sessionFile = logDir & "\session.json"
    If fso.FileExists(sessionFile) Or exitCode < 0 Then
        hexCode = "0x" & Hex(exitCode)
        msg = "OsdagBridge closed unexpectedly (exit code " & exitCode & " / " & hexCode & ")." & vbCrLf & vbCrLf & _
              "Crash logs are saved in:" & vbCrLf & logDir & vbCrLf & vbCrLf & _
              "A detailed crash report will also be shown next time you launch OsdagBridge." & vbCrLf & vbCrLf & _
              "Open the logs folder now?"
        ans = MsgBox(msg, vbYesNo + vbCritical, "OsdagBridge Unexpected Exit")
        If ans = vbYes And fso.FolderExists(logDir) Then
            objShell.Run "explorer.exe """ & logDir & """", 1, False
        End If
    End If
End If
