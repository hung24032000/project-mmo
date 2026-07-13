Option Explicit

Dim shell, fso, baseDir, adbOutput, lines, i, line, parts
Dim deviceCount, deviceId, workerId, cmd, pythonCmd

Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = baseDir

Function Q(value)
    Q = """" & value & """"
End Function

Sub RunHidden(command)
    shell.Run "cmd /c " & command, 0, False
End Sub

Function FileExists(value)
    FileExists = fso.FileExists(shell.ExpandEnvironmentStrings(value))
End Function

Function CommandWorks(command)
    Dim execObj
    On Error Resume Next
    Set execObj = shell.Exec("cmd /c " & command & " --version")
    If Err.Number <> 0 Then
        Err.Clear
        CommandWorks = False
        On Error GoTo 0
        Exit Function
    End If
    Do While execObj.Status = 0
        WScript.Sleep 100
    Loop
    CommandWorks = (execObj.ExitCode = 0)
    On Error GoTo 0
End Function

Function GetPythonCommand()
    Dim localPython
    localPython = "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"

    If CommandWorks("python") Then
        GetPythonCommand = "python"
    ElseIf FileExists(localPython) And CommandWorks(Q(shell.ExpandEnvironmentStrings(localPython))) Then
        GetPythonCommand = Q(shell.ExpandEnvironmentStrings(localPython))
    ElseIf CommandWorks("py -3") Then
        GetPythonCommand = "py -3"
    Else
        GetPythonCommand = ""
    End If
End Function

Function NormalizeSpaces(value)
    value = Replace(value, vbTab, " ")
    Do While InStr(value, "  ") > 0
        value = Replace(value, "  ", " ")
    Loop
    NormalizeSpaces = Trim(value)
End Function

Function GetCommandOutput(command)
    Dim execObj
    Set execObj = shell.Exec("cmd /c " & command)
    GetCommandOutput = execObj.StdOut.ReadAll
End Function

If Not fso.FolderExists(baseDir & "\data") Then
    fso.CreateFolder(baseDir & "\data")
End If

pythonCmd = GetPythonCommand()

If pythonCmd = "" Then
    RunHidden "cd /d " & Q(baseDir) & " && echo No usable Python was found. Please install Python 3 and run install.bat. > data\server.log"
    MsgBox "No usable Python was found. Please install Python 3 and run install.bat.", vbCritical, "TikTok Chest Tool"
    WScript.Quit
End If

RunHidden "cd /d " & Q(baseDir) & " && " & pythonCmd & " -m server.app > data\server.log 2>&1"

WScript.Sleep 8000

adbOutput = GetCommandOutput("adb devices")
lines = Split(adbOutput, vbCrLf)
deviceCount = 0

For i = 0 To UBound(lines)
    line = NormalizeSpaces(lines(i))
    If line <> "" And InStr(1, line, "List of devices", vbTextCompare) = 0 Then
        parts = Split(line, " ")
        If UBound(parts) >= 1 Then
            If parts(1) = "device" Then
                deviceCount = deviceCount + 1
                deviceId = parts(0)
                workerId = "worker_" & deviceCount & "_" & deviceId
                cmd = "cd /d " & Q(baseDir) & " && set ANDROID_DEVICE_ID=" & deviceId & "&& " & pythonCmd & " -m worker.worker --worker-id " & workerId & " > data\" & workerId & ".log 2>&1"
                RunHidden cmd
                WScript.Sleep 1500
            End If
        End If
    End If
Next

shell.Run "cmd /c start """" ""http://127.0.0.1:5050/dashboard""", 0, False

If deviceCount = 0 Then
    MsgBox "Server started, but no Android device was found in ADB device state.", vbInformation, "TikTok Chest Tool"
End If
