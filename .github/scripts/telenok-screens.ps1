# Screenshots of a freshly built Telenok.exe before login (CI, windows-latest).
# usage: pwsh telenok-screens.ps1 -Exe path\Telenok.exe -Out screens-dir
#
# The app starts with an empty -workdir in temp (no tdata, no account), nothing
# is typed into it and no login happens, so no keys or user data can appear.
# Screens (best effort, every step is attempted even if the previous one did not
# change anything; the whole screen is captured):
#   01-start           first screen, no feed
#   02-settings        settings, from the QR screen: language, connection/proxy
#   03-settings-closed after Escape
#   04-next            Enter: the QR login screen
#   05-phone           click on "Log in using phone number" (under the QR code)
#   06-phone-back      after Escape
param(
    [Parameter(Mandatory = $true)][string]$Exe,
    [Parameter(Mandatory = $true)][string]$Out,
    [int]$WindowTimeout = 60
)
$ErrorActionPreference = 'Stop'

Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class TelenokWin {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X, Y; }
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
    [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref POINT p);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, uint data, UIntPtr extra);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
'@
[void][TelenokWin]::SetProcessDPIAware()

New-Item -ItemType Directory -Force -Path $Out | Out-Null
$workdir = Join-Path ([System.IO.Path]::GetTempPath()) ('telenok-screens-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $workdir | Out-Null

function Save-Screen([string]$name) {
    $b = [System.Windows.Forms.SystemInformation]::VirtualScreen
    $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($b.Left, $b.Top, 0, 0, $bmp.Size)
    $path = Join-Path $Out ($name + '.png')
    $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    Write-Host "saved $path"
}

function Focus-Window($h) {
    [void][TelenokWin]::ShowWindow($h, 9)   # SW_RESTORE
    [void][TelenokWin]::SetForegroundWindow($h)
    Start-Sleep -Milliseconds 500
}

# Client point at fractions/offsets of the client area, in screen coordinates.
function Client-Point($h, [double]$fx, [int]$dx, [double]$fy, [int]$dy) {
    $r = New-Object TelenokWin+RECT
    [void][TelenokWin]::GetClientRect($h, [ref]$r)
    $p = New-Object TelenokWin+POINT
    $p.X = [int]($r.Right * $fx) + $dx
    $p.Y = [int]($r.Bottom * $fy) + $dy
    [void][TelenokWin]::ClientToScreen($h, [ref]$p)
    return $p
}

function Click($h, [double]$fx, [int]$dx, [double]$fy, [int]$dy) {
    Focus-Window $h
    $p = Client-Point $h $fx $dx $fy $dy
    Write-Host "click at $($p.X),$($p.Y)"
    [void][TelenokWin]::SetCursorPos($p.X, $p.Y)
    Start-Sleep -Milliseconds 200
    [TelenokWin]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)   # left down
    [TelenokWin]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)   # left up
}

function Send-Key($h, [string]$keys) {
    Focus-Window $h
    [System.Windows.Forms.SendKeys]::SendWait($keys)
}

$proc = Start-Process -FilePath $Exe -ArgumentList @('-workdir', $workdir) -PassThru
Write-Host "started pid $($proc.Id), workdir $workdir"
try {
    $h = [IntPtr]::Zero
    $deadline = (Get-Date).AddSeconds($WindowTimeout)
    while ((Get-Date) -lt $deadline) {
        $proc.Refresh()
        if ($proc.HasExited) { throw "Telenok exited with code $($proc.ExitCode) before showing a window" }
        if ($proc.MainWindowHandle -ne [IntPtr]::Zero) { $h = $proc.MainWindowHandle; break }
        Start-Sleep -Seconds 1
    }
    if ($h -eq [IntPtr]::Zero) {
        Save-Screen '00-no-window'
        throw "no window in $WindowTimeout s"
    }
    Write-Host "window $h after $([int]($WindowTimeout - ($deadline - (Get-Date)).TotalSeconds)) s"
    Start-Sleep -Seconds 8   # first paint, animations
    Focus-Window $h
    # 01-start.png is the proof that the app works: the workflow is red without it.
    $proc.Refresh()
    if ($proc.HasExited) { throw "Telenok exited with code $($proc.ExitCode) after its window opened" }
    Save-Screen '01-start'

    Send-Key $h '{ENTER}'
    Start-Sleep -Seconds 8
    Save-Screen '04-next'

    # "Settings", under the title bar on the right: the QR screen has it, the start one does not.
    Click $h 1.0 -59 0.0 51
    Start-Sleep -Seconds 3
    Save-Screen '02-settings'
    Send-Key $h '{ESC}'
    Start-Sleep -Seconds 2
    Save-Screen '03-settings-closed'

    # "Log in using phone number" link under the QR code.
    Click $h 0.5 0 0.0 490
    Start-Sleep -Seconds 4
    Save-Screen '05-phone'
    Send-Key $h '{ESC}'
    Start-Sleep -Seconds 2
    Save-Screen '06-phone-back'
}
finally {
    if (-not $proc.HasExited) {
        [void]$proc.CloseMainWindow()
        Start-Sleep -Seconds 3
        if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
    }
    # The workdir holds only what the app wrote before login; it is not uploaded.
    Remove-Item -Recurse -Force $workdir -ErrorAction SilentlyContinue
}
