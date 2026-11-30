# Remove what install\install.ps1 added:   powershell -ExecutionPolicy Bypass -File install\uninstall.ps1
# Your saved checks, settings and sign-ins stay in the data folder; the last lines say where.
& ([IO.Path]::Combine($PSScriptRoot, 'install.ps1')) -Action uninstall
exit $LASTEXITCODE
