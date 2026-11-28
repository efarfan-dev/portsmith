# Install Portsmith for you on Windows:   powershell -ExecutionPolicy Bypass -File install\install.ps1
# Run it again after an update to upgrade; your saved checks stay where they are.
# It finds a Python 3.9 or newer and hands over to install\portsmith_setup.py, which puts
# Portsmith in its own environment (never the system Python) and writes a portsmith.cmd command.
param([string]$Action = "install")
$setup = Join-Path $PSScriptRoot "portsmith_setup.py"
$check = "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)"
$candidates = @()
if ($env:PORTSMITH_PYTHON) { $candidates += , @($env:PORTSMITH_PYTHON) }
$candidates += , @("py", "-3")
$candidates += , @("python")
$candidates += , @("python3")
foreach ($candidate in $candidates) {
    $exe = $candidate[0]
    $first = @($candidate | Select-Object -Skip 1)
    if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
    # The Microsoft Store placeholder called "python" fails this test, so it is skipped.
    try { & $exe @first -c $check 2>$null | Out-Null; $works = ($LASTEXITCODE -eq 0) } catch { $works = $false }
    if ($works) {
        & $exe @first -I $setup $Action
        exit $LASTEXITCODE
    }
}
[Console]::Error.WriteLine("Portsmith needs Python 3.9 or newer, and none was found. Install one from https://www.python.org/downloads/ , then run this again.")
exit 1
