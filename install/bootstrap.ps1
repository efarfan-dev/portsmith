# Bootstrap functions for the extracted installer and the release entry point.
# Load these commands from the running PowerShell even if another version set PSModulePath.
Import-Module ([IO.Path]::Combine($PSHOME, 'Modules', 'Microsoft.PowerShell.Management', 'Microsoft.PowerShell.Management.psd1')) -Scope Local -ErrorAction Stop
Import-Module ([IO.Path]::Combine($PSHOME, 'Modules', 'Microsoft.PowerShell.Utility', 'Microsoft.PowerShell.Utility.psd1')) -Scope Local -ErrorAction Stop

$PortsmithUvVersion = '0.13.10'
$PortsmithPythonSeries = '3.13'
$PortsmithBootMarker = 'Portsmith-managed-Python-v1'

function Get-PortsmithBootFolder {
    Join-Path $env:LOCALAPPDATA 'Mission Control Next\bootstrap-python'
}

function Test-PortsmithOwnedBootFolder([string]$Folder) {
    $item = Get-Item -LiteralPath $Folder -Force -ErrorAction SilentlyContinue
    if (!$item -or !$item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { return $false }
    $marker = Get-Item -LiteralPath (Join-Path $Folder 'owner') -Force -ErrorAction SilentlyContinue
    if (!$marker -or $marker.PSIsContainer -or ($marker.Attributes -band [IO.FileAttributes]::ReparsePoint)) { return $false }
    return ((Get-Content -Raw -LiteralPath $marker.FullName).Trim() -ceq $PortsmithBootMarker)
}

function Test-PortsmithPython([string]$Exe) {
    try {
        & $Exe -I -c 'import ensurepip, sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

function Find-PortsmithPython {
    $boot = Get-PortsmithBootFolder
    if (Test-PortsmithOwnedBootFolder $boot) {
        $pointer = Get-Item -LiteralPath (Join-Path $boot 'interpreter') -ErrorAction SilentlyContinue
        if ($pointer -and !$pointer.PSIsContainer -and !($pointer.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            $relative = (Get-Content -Raw -LiteralPath $pointer.FullName).Trim()
            if ($relative -match '^python[\\/]' -and ($relative -split '[\\/]') -notcontains '..') {
                $managed = Join-Path $boot $relative
                if ((Test-Path -LiteralPath $managed -PathType Leaf) -and (Test-PortsmithPython $managed)) {
                    return $managed
                }
            }
        }
    }
    foreach ($candidate in @($env:PORTSMITH_PYTHON, 'python', 'python3')) {
        if (!$candidate) { continue }
        $application = Get-Command $candidate -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        # Avoid invoking the Microsoft Store app execution alias.
        if ($application -and $application.Source -notmatch '[\\/]Microsoft[\\/]WindowsApps[\\/]' -and
            (Test-PortsmithPython $application.Source)) {
            return $application.Source
        }
    }
    # Listing installed runtimes cannot start the Python Install Manager's automatic download.
    $launcher = Get-Command py -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($launcher) {
        foreach ($line in (& $launcher.Source -0p 2>$null)) {
            if ($line -match '\s((?:[A-Za-z]:[\\/]|\\\\).+)$') {
                $listed = $Matches[1].Trim()
                if ((Test-Path -LiteralPath $listed -PathType Leaf) -and (Test-PortsmithPython $listed)) {
                    return $listed
                }
            }
        }
    }
}

function New-PortsmithScratch {
    $path = Join-Path ([IO.Path]::GetTempPath()) ('portsmith-' + [Guid]::NewGuid().ToString('N'))
    $null = New-Item -Path $path -ItemType Directory -ErrorAction Stop
    return $path
}

function Get-PortsmithHttps([string]$Url, [string]$Destination) {
    $previous = [Net.ServicePointManager]::SecurityProtocol
    $client = [Net.WebClient]::new()
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $client.DownloadFile($Url, $Destination)
    } finally {
        [Net.ServicePointManager]::SecurityProtocol = $previous
        $client.Dispose()
    }
}

function Get-PortsmithSha256([string]$Path) {
    $stream = [IO.File]::OpenRead($Path)
    try {
        $sha256 = [System.Security.Cryptography.SHA256]::Create()
        try { return [BitConverter]::ToString($sha256.ComputeHash($stream)).Replace('-', '') }
        finally { $sha256.Dispose() }
    } finally { $stream.Dispose() }
}

function Expand-PortsmithZip([string]$Archive, [string]$Destination) {
    if ($PSVersionTable.PSEdition -eq 'Desktop') {
        Add-Type -AssemblyName System.IO.Compression.FileSystem -ErrorAction Stop
    }
    [IO.Compression.ZipFile]::ExtractToDirectory($Archive, $Destination)
}

function Install-PortsmithPython {
    if ($env:PORTSMITH_NO_BOOTSTRAP -eq '1') {
        throw 'No usable Python was found and the Portsmith Python download was declined.'
    }
    # GitHub release asset SHA-256 for uv 0.13.10.
    $architecture = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
    switch ($architecture) {
        'ARM64' { $target = 'aarch64-pc-windows-msvc'; $digest = 'f223bcd3fa010174ffeeb885cc1d5334bb81388640c65baa5b8b42b47017337e' }
        'AMD64' { $target = 'x86_64-pc-windows-msvc'; $digest = '297b3881fe1adfb922becc2c1613202abb41dc83ea5ff43d472aa087ca1f8683' }
        default { throw 'This installer supplies Python for x64 and ARM64 computers.' }
    }
    $boot = Get-PortsmithBootFolder
    if (Get-Item -LiteralPath $boot -Force -ErrorAction SilentlyContinue) {
        throw "Portsmith's private Python folder already exists and cannot be used."
    }
    Write-Host "Portsmith will download uv $PortsmithUvVersion and a private Python $PortsmithPythonSeries from Astral releases on GitHub (use -NoBootstrap to decline)."
    $temporary = New-PortsmithScratch
    $owned = $false
    $ready = $false
    $before = @(Get-ChildItem Env:UV_*)
    try {
        $archive = Join-Path $temporary 'uv.zip'
        Get-PortsmithHttps "https://github.com/astral-sh/uv/releases/download/$PortsmithUvVersion/uv-$target.zip" $archive
        if ((Get-PortsmithSha256 $archive) -ine $digest) {
            throw 'The uv download did not match its reviewed SHA-256.'
        }
        Expand-PortsmithZip $archive $temporary
        $uv = Join-Path $temporary 'uv.exe'
        $null = New-Item -Path (Split-Path -Parent $boot) -ItemType Directory -Force -ErrorAction Stop
        $null = New-Item -Path $boot -ItemType Directory -ErrorAction Stop
        $owned = $true
        Set-Content -LiteralPath (Join-Path $boot 'owner') -Value $PortsmithBootMarker -Encoding ASCII -ErrorAction Stop
        Get-ChildItem Env:UV_* | Remove-Item
        $env:UV_PYTHON_INSTALL_DIR = Join-Path $boot 'python'
        $env:UV_PYTHON_BIN_DIR = Join-Path $temporary 'bin'
        $env:UV_PYTHON_CACHE_DIR = Join-Path $temporary 'python-cache'
        $env:UV_CACHE_DIR = Join-Path $temporary 'cache'
        & $uv --no-config --no-progress python install --no-bin --no-registry $PortsmithPythonSeries | Out-Host
        if ($LASTEXITCODE -ne 0) { throw 'Portsmith could not download its private Python.' }
        $found = (& $uv --no-config --no-progress python find --managed-python --no-python-downloads $PortsmithPythonSeries)
        if ($LASTEXITCODE -ne 0 -or !$found) { throw 'Portsmith could not find its private Python.' }
        $found = $found.Trim()
        $prefix = $boot.TrimEnd('\') + '\'
        if (!$found.StartsWith($prefix + 'python\', [StringComparison]::OrdinalIgnoreCase) -or !(Test-PortsmithPython $found)) {
            throw 'The Python download did not return an interpreter in the private Portsmith folder.'
        }
        Set-Content -LiteralPath (Join-Path $boot 'interpreter') -Value $found.Substring($prefix.Length) -Encoding UTF8 -ErrorAction Stop
        $ready = $true
        return $found
    } finally {
        Get-ChildItem Env:UV_* | Remove-Item
        foreach ($variable in $before) { Set-Item -Path ("Env:" + $variable.Name) -Value $variable.Value }
        Remove-Item -LiteralPath $temporary -Recurse -Force -ErrorAction SilentlyContinue
        if ($owned -and !$ready) { Remove-Item -LiteralPath $boot -Recurse -Force -ErrorAction SilentlyContinue }
    }
}

function Remove-PortsmithBootstrap {
    $boot = Get-PortsmithBootFolder
    if (Test-PortsmithOwnedBootFolder $boot) {
        Remove-Item -LiteralPath $boot -Recurse -Force -ErrorAction Stop
        Write-Host "Removed $boot"
    }
}
