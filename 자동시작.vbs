' AI Office: start server.js hidden in the background (used at Windows login).
' If the server is already running, the new one exits at once (port in use), so running twice is safe.
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir
sh.Run "cmd /c node server.js >> data\server.log 2>&1", 0, False
