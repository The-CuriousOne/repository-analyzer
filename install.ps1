# Repository Analyzer installer for Windows PowerShell 5.1+
# Run from the project folder with:
#   Set-ExecutionPolicy -Scope Process Bypass -Force; .\install.ps1
# The execution-policy change applies only to the current PowerShell process.

#requires -Version 5.1

$ErrorActionPreference = 'Stop'

function Write-Step {
    param([Parameter(Mandatory = $true)][string]$Message)
    Write-Host "`n==> $Message" -ForegroundColor Cyan
}

function Get-NormalizedPathEntry {
    param([string]$Path)

    if ([string]::IsNullOrWhiteSpace($Path)) {
        return ''
    }

    try {
        return [System.IO.Path]::GetFullPath($Path.Trim().Trim('"')).TrimEnd('\')
    }
    catch {
        return $Path.Trim().Trim('"').TrimEnd('\')
    }
}

try {
    # Resolve the project location from this script, not the current directory.
    $projectRoot = [System.IO.Path]::GetFullPath($PSScriptRoot)
    $pyprojectPath = Join-Path $projectRoot 'pyproject.toml'
    $packagePath = Join-Path $projectRoot 'src\repo_analyzer'
    $venvPath = Join-Path $projectRoot '.venv'
    $venvPython = Join-Path $venvPath 'Scripts\python.exe'
    $venvScripts = Join-Path $venvPath 'Scripts'
    $consoleScript = Join-Path $venvScripts 'repo-analyzer.exe'

    if (-not (Test-Path -LiteralPath $pyprojectPath -PathType Leaf)) {
        throw 'Could not find pyproject.toml beside install.ps1. Extract the complete Repository Analyzer project and run this installer from its folder.'
    }

    if (-not (Test-Path -LiteralPath $packagePath -PathType Container)) {
        throw 'Could not find src\repo_analyzer. The project folder appears incomplete.'
    }

    Write-Host 'Repository Analyzer setup' -ForegroundColor Green
    Write-Host "Project folder: $projectRoot"

    # Find Python 3. Prefer the Windows Python Launcher, then python on PATH.
    if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
        Write-Step 'Locating Python 3'

        $pythonLauncher = Get-Command 'py' -ErrorAction SilentlyContinue
        $pythonCommand = Get-Command 'python' -ErrorAction SilentlyContinue
        $basePython = $null
        $basePythonArgs = @()

        if ($null -ne $pythonLauncher) {
            & $pythonLauncher.Source -3 --version
            if ($LASTEXITCODE -eq 0) {
                $basePython = $pythonLauncher.Source
                $basePythonArgs = @('-3')
            }
        }

        if ($null -eq $basePython -and $null -ne $pythonCommand) {
            & $pythonCommand.Source --version
            if ($LASTEXITCODE -eq 0) {
                $basePython = $pythonCommand.Source
                $basePythonArgs = @()
            }
        }

        if ($null -eq $basePython) {
            throw 'Python 3 was not found. Install Python 3 and ensure either the Python Launcher (py) or python command is available on PATH, then run this installer again.'
        }

        Write-Step 'Creating the project virtual environment'
        & $basePython @basePythonArgs -m venv $venvPath
        if ($LASTEXITCODE -ne 0) {
            throw 'Creating the virtual environment failed.'
        }
    }
    else {
        Write-Step 'Found the existing project virtual environment'
    }

    if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
        throw "The virtual environment was not created correctly: $venvPython"
    }

    Write-Step 'Installing Repository Analyzer and its declared dependencies'
    Push-Location $projectRoot
    try {
        & $venvPython -m pip install .
        if ($LASTEXITCODE -ne 0) {
            throw 'Package installation failed. Check your internet connection and pyproject.toml dependencies, then run this installer again.'
        }
    }
    finally {
        Pop-Location
    }

    if (-not (Test-Path -LiteralPath $consoleScript -PathType Leaf)) {
        throw "Installation completed, but repo-analyzer.exe was not created: $consoleScript. Check [project.scripts] in pyproject.toml."
    }

    Write-Step 'Adding Repository Analyzer to your Windows user PATH'

    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $normalizedScripts = Get-NormalizedPathEntry $venvScripts
    $userEntries = @()

    if (-not [string]::IsNullOrWhiteSpace($userPath)) {
        $userEntries = @(
            $userPath -split ';' |
                ForEach-Object { Get-NormalizedPathEntry $_ } |
                Where-Object { -not [string]::IsNullOrWhiteSpace($_) }
        )
    }

    $alreadyInUserPath = $false
    foreach ($entry in $userEntries) {
        if ([string]::Equals($entry, $normalizedScripts, [StringComparison]::OrdinalIgnoreCase)) {
            $alreadyInUserPath = $true
            break
        }
    }

    if (-not $alreadyInUserPath) {
        $newUserPath = if ([string]::IsNullOrWhiteSpace($userPath)) {
            $venvScripts
        }
        else {
            "$userPath;$venvScripts"
        }

        [Environment]::SetEnvironmentVariable('Path', $newUserPath, 'User')
        Write-Host 'Added the virtual environment Scripts directory to your Windows user PATH.' -ForegroundColor Green
    }
    else {
        Write-Host 'The virtual environment Scripts directory is already in your Windows user PATH.' -ForegroundColor Yellow
    }

    # Update the PowerShell process running this script, so the command is
    # available immediately when the script is run directly as .\install.ps1.
    $processEntries = @(
        $env:Path -split ';' |
            ForEach-Object { Get-NormalizedPathEntry $_ }
    )

    $alreadyInProcessPath = $false
    foreach ($entry in $processEntries) {
        if ([string]::Equals($entry, $normalizedScripts, [StringComparison]::OrdinalIgnoreCase)) {
            $alreadyInProcessPath = $true
            break
        }
    }

    if (-not $alreadyInProcessPath) {
        $env:Path = "$venvScripts;$env:Path"
    }

    # Notify Windows applications (including the shell host) that the User PATH
    # changed. This helps newly opened terminals inherit the updated PATH.
    try {
        if (-not ('RepoAnalyzerEnvironmentBroadcast' -as [type])) {
            Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

public static class RepoAnalyzerEnvironmentBroadcast
{
    [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Auto)]
    public static extern IntPtr SendMessageTimeout(
        IntPtr hWnd,
        uint Msg,
        UIntPtr wParam,
        string lParam,
        uint fuFlags,
        uint uTimeout,
        out UIntPtr lpdwResult);
}
'@ -ErrorAction Stop
        }

        $broadcastResult = [UIntPtr]::Zero
        [void][RepoAnalyzerEnvironmentBroadcast]::SendMessageTimeout(
            [IntPtr]0xffff,
            0x001A,
            [UIntPtr]::Zero,
            'Environment',
            0x0002,
            5000,
            [ref]$broadcastResult
        )
    }
    catch {
        # PATH has already been written to the registry and current process.
        # Broadcasting is a convenience; it must not invalidate installation.
        Write-Warning 'Windows could not broadcast the environment change. Newly opened terminals may need a full restart or sign-out/sign-in to pick up the updated PATH.'
    }

    Write-Step 'Verifying the installed command'
    & $consoleScript --help | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw 'The repo-analyzer command was installed, but its verification failed.'
    }

    Write-Host ''
    Write-Host 'INSTALLATION COMPLETED SUCCESSFULLY' -ForegroundColor Green
    Write-Host "Command: $consoleScript"
    Write-Host ''
    Write-Host 'You can now run this immediately in this PowerShell window:' -ForegroundColor Green
    Write-Host '    repo-analyzer'
    Write-Host ''
    Write-Host 'The command is also added to your Windows user PATH for future terminals.'
    Write-Host 'Keep the project folder in its current location. If you move it, run install.ps1 again.'
}
catch {
    Write-Host ''
    Write-Host 'INSTALLATION FAILED' -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
    throw
}
