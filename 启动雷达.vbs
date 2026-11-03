Option Explicit

Function Health(u)
    On Error Resume Next
    Dim xhr
    Set xhr = CreateObject("MSXML2.XMLHTTP.6.0")
    xhr.Open "GET", u & "/api/health", False
    xhr.Send
    Health = (Err.Number = 0 And xhr.Status = 200)
    On Error GoTo 0
End Function

Dim fso, sh, root, url, urlFile, i, edge, edge2, opened, savedUrl
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

root = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = root
url = "http://127.0.0.1:8770"
urlFile = root & "\data\desktop_url.txt"

' A previous explicit Stop sets this flag; starting again clears it.
If fso.FileExists(root & "\data\stopped.flag") Then
    fso.DeleteFile root & "\data\stopped.flag", True
End If

If fso.FileExists(urlFile) Then
    savedUrl = Trim(fso.OpenTextFile(urlFile, 1).ReadAll)
    If Len(savedUrl) > 0 Then url = savedUrl
End If

If Not Health(url) Then
    ' Start the local Python service without a console window.
    sh.Run "cmd /c pythonw run.py --no-browser >> data\desktop.log 2>&1", 0, False
    For i = 1 To 80
        WScript.Sleep 500
        If Health(url) Then Exit For
    Next
    If fso.FileExists(urlFile) Then
        savedUrl = Trim(fso.OpenTextFile(urlFile, 1).ReadAll)
        If Len(savedUrl) > 0 Then url = savedUrl
    End If
End If

If Not Health(url) Then
    MsgBox "OKX Radar failed to start. Run start.bat to see the error, or check data\radar.log.", 16, "OKX Radar"
    WScript.Quit 1
End If

' Keep the backend alive if it crashes; the mutex inside avoids duplicates.
sh.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & root & "\watchdog.ps1""", 0, False

' If the app window is already open, focus it instead of opening a duplicate.
Dim activated
activated = sh.AppActivate("OKX Radar")
If activated Then WScript.Quit 0

edge = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
edge2 = "C:\Program Files\Microsoft\Edge\Application\msedge.exe"
opened = False

If fso.FileExists(edge) Then
    sh.Run """" & edge & """ --app=" & url & " --window-size=1500,1000 --no-first-run", 1, False
    opened = True
ElseIf fso.FileExists(edge2) Then
    sh.Run """" & edge2 & """ --app=" & url & " --window-size=1500,1000 --no-first-run", 1, False
    opened = True
End If

If Not opened Then
    sh.Run url, 1, False
End If
