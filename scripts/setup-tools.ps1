# Once per PC, and only for verify.ps1: installs Microsoft's report command-line tools into .tools (ignored by Git).
$ErrorActionPreference = 'Stop'
$tools = Join-Path (Split-Path $PSScriptRoot) '.tools'
if (-not (Get-Command npm.cmd -EA SilentlyContinue)) { throw 'Node.js is not installed or not on the PATH' }
$dll = @((Get-AppxPackage *PowerBIDesktop* | ForEach-Object InstallLocation), "$env:ProgramFiles\Microsoft Power BI Desktop") | Where-Object { $_ } |
    ForEach-Object { Join-Path $_ 'bin\Microsoft.PowerBI.AdomdClient.dll' } | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $dll) { throw 'Power BI Desktop was not found. Install it from the Microsoft Store first.' }
New-Item -ItemType Directory -Force $tools | Out-Null
Copy-Item $dll $tools -Force
if (-not (Test-Path "$tools\package.json")) { '{"name":"texas-warn-tools","private":true}' | Out-File "$tools\package.json" -Encoding ascii }
npm.cmd install --prefix $tools --no-audit --no-fund '@microsoft/powerbi-report-authoring-cli@0.5.0' '@microsoft/powerbi-desktop-bridge-cli@1.1.0'
if ($LASTEXITCODE) { throw 'npm install failed' }
"Tools ready in $tools"
