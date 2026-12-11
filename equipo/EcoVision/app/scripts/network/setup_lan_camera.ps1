<#
.SYNOPSIS
    Configura 100% offline la red LAN para usar celulares como webcam por QR en EcoVision:
    1) Genera certificado TLS autofirmado local (backend/data/certs/local_cam.{crt,key})
       con SANs para todas las IPs LAN activas + Hotspot Windows + localhost (puerto 8443).
    2) Configura las reglas de entrada de Firewall de Windows para TCP 3000, 8000 y 8443
       en perfiles Private y Public (requiere consola de Administrador o acepta UAC).
#>
[CmdletBinding()]
param(
    [switch]$SkipFirewall,
    [switch]$FirewallOnly
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$CertDir = Join-Path $RepoRoot "backend\data\certs"
$CrtPath = Join-Path $CertDir "local_cam.crt"
$KeyPath = Join-Path $CertDir "local_cam.key"
$CfgPath = Join-Path $CertDir "openssl_san.cnf"

function Find-OpenSsl {
    $candidates = @(
        "C:\Program Files\Git\usr\bin\openssl.exe",
        "C:\Program Files (x86)\Git\usr\bin\openssl.exe"
    )
    foreach ($c in $candidates) {
        if (Test-Path $c) { return $c }
    }
    $cmd = Get-Command openssl -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

if (-not $FirewallOnly) {
    $openssl = Find-OpenSsl
    if (-not $openssl) {
        Write-Error "No se encontró openssl.exe (instala Git for Windows o OpenSSL para generar el certificado local)."
        exit 1
    }

    New-Item -ItemType Directory -Force -Path $CertDir | Out-Null

    $ips = @("127.0.0.1", "192.168.137.1")
    Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object {
            $_.IPAddress -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[0-1])\.)'
        } |
        ForEach-Object {
            if ($ips -notcontains $_.IPAddress) { $ips += $_.IPAddress }
        }

    $sanLines = @("DNS.1 = localhost")
    $idx = 1
    foreach ($ip in $ips) {
        $sanLines += "IP.$idx = $ip"
        $idx++
    }

    $opensslCfg = @"
[req]
default_bits       = 2048
prompt             = no
default_md         = sha256
distinguished_name = dn
x509_extensions    = v3_req

[dn]
CN = EcoVision Local Camera

[v3_req]
subjectAltName = @alt_names
basicConstraints = CA:FALSE
keyUsage = digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth

[alt_names]
$($sanLines -join "`r`n")
"@
    [System.IO.File]::WriteAllText($CfgPath, $opensslCfg, [System.Text.UTF8Encoding]::new($false))

    Write-Host "[EcoVision LAN] Generando certificado TLS local 100% offline para IPs: $($ips -join ', ')"
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $openssl req -x509 -nodes -days 365 -newkey rsa:2048 `
        -keyout $KeyPath -out $CrtPath -config $CfgPath 2>$null
    $opensslExit = $LASTEXITCODE
    $ErrorActionPreference = $prevEap

    if ($opensslExit -ne 0 -or -not (Test-Path $CrtPath) -or -not (Test-Path $KeyPath)) {
        Write-Error "Error generando certificado TLS local (exit=$opensslExit)."
        exit 1
    }
    Write-Host "[EcoVision LAN] Certificado listo: $CrtPath"
}

if (-not $SkipFirewall) {
    $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator
    )
    if (-not $isAdmin) {
        Write-Warning "Para abrir los puertos TCP 3000, 8000 y 8443 en Windows Firewall se requieren permisos de Administrador."
        Write-Host "Ejecuta en una PowerShell como Administrador:" -ForegroundColor Yellow
        Write-Host "  powershell -ExecutionPolicy Bypass -File `"$PSCommandPath`" -FirewallOnly" -ForegroundColor Cyan
        exit 0
    }

    $rules = @(
        @{ Name = "EcoVision Frontend (TCP 3000)"; Port = 3000 },
        @{ Name = "EcoVision Backend API (TCP 8000)"; Port = 8000 },
        @{ Name = "EcoVision Mobile HTTPS Cam (TCP 8443)"; Port = 8443 }
    )
    foreach ($r in $rules) {
        $existing = Get-NetFirewallRule -DisplayName $r.Name -ErrorAction SilentlyContinue
        if ($existing) {
            Remove-NetFirewallRule -DisplayName $r.Name | Out-Null
        }
        New-NetFirewallRule `
            -DisplayName $r.Name `
            -Direction Inbound `
            -Action Allow `
            -Protocol TCP `
            -LocalPort $r.Port `
            -Profile Private,Public `
            -Enabled True | Out-Null
        Write-Host "[EcoVision Firewall] Regla creada: $($r.Name) (Private + Public)" -ForegroundColor Green
    }
}
