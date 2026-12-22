# SmartMail Startup Script
# Runs backend (FastAPI) then frontend (Vite)

Write-Host "=== SmartMail Starting ===" -ForegroundColor Green

# Start Backend using absolute path
Write-Host "Step 1: Starting Backend (FastAPI) on port 8081..." -ForegroundColor Yellow
& "D:\project\smart-mail\backend\.venv\Scripts\python.exe" -m uvicorn app.main:app --port 8081
if ($?) {
    Write-Host "Backend started successfully" -ForegroundColor Green
} else {
    Write-Host "ERROR: Backend failed to start" -ForegroundColor Red
    Write-Host "Try running: & \"D:\project\smart-mail\backend\.venv\Scripts\python.exe\" -m uvicorn app.main:app --port 8081"
    return
}

# Start Frontend using absolute path
Write-Host ""
Write-Host "Step 2: Starting Frontend (Vite) on port 5173..." -ForegroundColor Yellow
& "D:\project\smart-mail\apps\web\.bin\node" "D:\project\smart-mail\apps\web\.bin\vite"
if ($?) {
    Write-Host "Frontend started successfully" -ForegroundColor Green
} else {
    Write-Host "ERROR: Frontend failed to start" -ForegroundColor Red
    Write-Host "Try running: & \"D:\project\smart-mail\apps\web\.bin\node\" \"D:\project\smart-mail\apps\web\.bin\vite\""
}