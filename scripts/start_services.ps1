$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

# 0. Start Ollama (port 11434) if not listening
if (!(netstat -ano | Select-String ":11434\s")) {
    $ollamaExe = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
    if (Test-Path $ollamaExe) {
        Start-Process -FilePath $ollamaExe -ArgumentList "serve" -WindowStyle Minimized
        Write-Host "Started Ollama on :11434"
    }
}

# 1. Start LanguageTool (port 8081) if not listening
if (!(netstat -ano | Select-String ":8081\s")) {
    $java = (Get-ChildItem "C:\Program Files\Eclipse Adoptium" -Recurse -Filter "java.exe" -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName)
    if ($java) {
        Start-Process -FilePath $java -ArgumentList "-cp","tools\LanguageTool-6.6\languagetool-server.jar","org.languagetool.server.HTTPServer","--port","8081" -WindowStyle Minimized
        Write-Host "Started LanguageTool on :8081"
    }
}

# 2. Start LibreOffice Headless UNO (port 2002) if not listening
if (!(netstat -ano | Select-String ":2002\s")) {
    New-Item -ItemType Directory -Path "C:\temp\lo_profile_api" -Force | Out-Null
    Start-Process -FilePath "C:\Program Files\LibreOffice\program\soffice.exe" -ArgumentList "--headless","--invisible","--norestore","-env:UserInstallation=file:///C:/temp/lo_profile_api",'--accept="socket,host=127.0.0.1,port=2002;urp;"' -WindowStyle Minimized
    Write-Host "Started LibreOffice Headless UNO on :2002"
}

# 3. Start FastAPI (port 8000)
Write-Host "Starting FastAPI on http://localhost:8000 ..."
& "$root\.venv\Scripts\uvicorn.exe" app.main:app --reload
