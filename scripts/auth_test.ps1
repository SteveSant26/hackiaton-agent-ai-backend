# Simple PowerShell script to test auth endpoints
$base = "http://127.0.0.1:8080"

Write-Host "=== 1) Register user ==="
$registerBody = @{ email = "user1@example.com"; password = "Test1234!" } | ConvertTo-Json -Compress
try { $reg = Invoke-RestMethod -Method POST -Uri "$base/auth/register" -ContentType 'application/json' -Body $registerBody -ErrorAction Stop; $reg | ConvertTo-Json } catch { Write-Host "Register error:" $_.Exception.Message }

Write-Host "=== 2) Duplicate register (should fail) ==="
try { $reg2 = Invoke-RestMethod -Method POST -Uri "$base/auth/register" -ContentType 'application/json' -Body $registerBody -ErrorAction Stop; $reg2 | ConvertTo-Json } catch { Write-Host "Duplicate register error (expected):" $_.Exception.Message }

Write-Host "=== 3) Login ==="
$loginBody = $registerBody
try { $login = Invoke-RestMethod -Method POST -Uri "$base/auth/login" -ContentType 'application/json' -Body $loginBody -ErrorAction Stop; $login | ConvertTo-Json; $token = $login.token.access_token } catch { Write-Host "Login error:" $_.Exception.Message }

if (-not $token) { Write-Host "No token generated. Exiting."; exit 1 }

Write-Host "=== 4) Current user (/auth/me) ==="
try { $me = Invoke-RestMethod -Method GET -Uri "$base/auth/me" -Headers @{ Authorization = "Bearer $token" } -ErrorAction Stop; $me | ConvertTo-Json } catch { Write-Host "Me error:" $_.Exception.Message }

Write-Host "=== 5) Bad password login (should fail) ==="
$badBody = @{ email = "user1@example.com"; password = "WrongPass1!" } | ConvertTo-Json -Compress
try { $bad = Invoke-RestMethod -Method POST -Uri "$base/auth/login" -ContentType 'application/json' -Body $badBody -ErrorAction Stop; $bad | ConvertTo-Json } catch { Write-Host "Bad login error (expected):" $_.Exception.Message }

Write-Host "=== 6) Invalid token /auth/me (should fail) ==="
try { $badMe = Invoke-RestMethod -Method GET -Uri "$base/auth/me" -Headers @{ Authorization = "Bearer XYZ" } -ErrorAction Stop; $badMe | ConvertTo-Json } catch { Write-Host "Invalid token me error (expected):" $_.Exception.Message }

Write-Host "=== Tests finished ==="
