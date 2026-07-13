Option Explicit

Dim wmi, processes, process, killed

Set wmi = GetObject("winmgmts:\\.\root\cimv2")
Set processes = wmi.ExecQuery("SELECT ProcessId, CommandLine FROM Win32_Process WHERE Name='python.exe' OR Name='pythonw.exe' OR Name='cmd.exe'")

killed = 0

For Each process In processes
    If Not IsNull(process.CommandLine) Then
        If InStr(1, process.CommandLine, "server.app", vbTextCompare) > 0 _
            Or InStr(1, process.CommandLine, "worker.worker", vbTextCompare) > 0 Then
            process.Terminate
            killed = killed + 1
        End If
    End If
Next

MsgBox "Stopped " & killed & " TikTok Chest Tool process(es).", vbInformation, "TikTok Chest Tool"
