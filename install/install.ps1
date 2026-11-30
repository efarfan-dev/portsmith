# Install or upgrade Portsmith for the current user.
param([ValidateSet('install', 'uninstall')][string]$Action = 'install', [switch]$NoBootstrap)
. ([IO.Path]::Combine($PSScriptRoot, 'bootstrap.ps1'))
try {
    $python = Find-PortsmithPython
    if (!$python) {
        if ($Action -ne 'install') { throw 'Use a working Python 3.9 or newer to remove Portsmith.' }
        if ($NoBootstrap) { throw 'No usable Python was found and the Portsmith Python download was declined.' }
        $python = Install-PortsmithPython
    }
    & $python -I (Join-Path $PSScriptRoot 'portsmith_setup.py') $Action
    $result = $LASTEXITCODE
    if ($Action -eq 'uninstall' -and $result -eq 0) { Remove-PortsmithBootstrap }
    exit $result
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
