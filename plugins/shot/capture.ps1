param(
  [Parameter(Mandatory=$true)][string]$Path,
  [string]$Mode = "screen",
  [int]$Left = 0, [int]$Top = 0, [int]$Width = 0, [int]$Height = 0,
  [long]$Hwnd = 0,
  [string]$CutFrac = ""
)
# Capture: screen/region via CopyFromScreen, window via PrintWindow
# (PrintWindow also works when the window is occluded or moved off-screen).
# ASCII only on purpose: Windows PowerShell 5.1 reads .ps1 as ANSI by default.
# Param names avoid -H/-W prefixes colliding with -Hwnd.
# -CutFrac "x,y,w,h" (0..1 fractions) crops the result; used by the wx plugin
# to grab only the conversation-list / chat area of a window.
Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition @"
using System;
using System.Drawing;
using System.Runtime.InteropServices;
public class WhaleCap {
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
"@
function Get-CutBitmap($bmp, $frac) {
  if (-not $frac) { return $bmp }
  $q = $frac -split ','
  if ($q.Count -ne 4) { return $bmp }
  $x = [int]([double]$q[0] * $bmp.Width); $y = [int]([double]$q[1] * $bmp.Height)
  $w = [int]([double]$q[2] * $bmp.Width); $h = [int]([double]$q[3] * $bmp.Height)
  if ($w -lt 1 -or $h -lt 1) { return $bmp }
  if ($x -lt 0) { $x = 0 }
  if ($y -lt 0) { $y = 0 }
  if ($x + $w -gt $bmp.Width) { $w = $bmp.Width - $x }
  if ($y + $h -gt $bmp.Height) { $h = $bmp.Height - $y }
  if ($w -lt 1 -or $h -lt 1) { return $bmp }
  $rect = New-Object System.Drawing.Rectangle $x, $y, $w, $h
  $c = $bmp.Clone($rect, $bmp.PixelFormat)
  $bmp.Dispose()
  return $c
}

# DPI unaware would return virtualized (DIP) window rects, cropping the capture.
[WhaleCap]::SetProcessDPIAware() | Out-Null
$h = [System.IntPtr]$Hwnd
try {
  if ($Mode -eq "window" -and $h -ne [System.IntPtr]::Zero) {
    $r = New-Object WhaleCap+RECT
    [WhaleCap]::GetWindowRect($h, [ref]$r) | Out-Null
    $cw = [Math]::Max(1, $r.Right - $r.Left); $ch = [Math]::Max(1, $r.Bottom - $r.Top)
    $bmp = New-Object System.Drawing.Bitmap $cw, $ch
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $dc = $g.GetHdc()
    $ok = [WhaleCap]::PrintWindow($h, $dc, 2)
    $g.ReleaseHdc($dc)
    $g.Dispose()
    if (-not $ok) { $bmp.Dispose(); Write-Output "ERR printwindow=false"; exit 3 }
    $bmp = Get-CutBitmap $bmp $CutFrac
    $bmp.Save($Path, [System.Drawing.Imaging.ImageFormat]::Png)
    Write-Output ("OK " + $bmp.Width + "x" + $bmp.Height)
    $bmp.Dispose()
    exit 0
  }
  if ($Mode -eq "region") {
    $cw = [Math]::Max(1, $Width); $ch = [Math]::Max(1, $Height)
  } else {
    Add-Type -AssemblyName System.Windows.Forms
    $vs = [System.Windows.Forms.SystemInformation]::VirtualScreen
    $Left = $vs.Left; $Top = $vs.Top; $cw = $vs.Width; $ch = $vs.Height
  }
  $bmp = New-Object System.Drawing.Bitmap $cw, $ch
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.CopyFromScreen($Left, $Top, 0, 0, $bmp.Size)
  $g.Dispose()
  $bmp = Get-CutBitmap $bmp $CutFrac
  $bmp.Save($Path, [System.Drawing.Imaging.ImageFormat]::Png)
  Write-Output ("OK " + $bmp.Width + "x" + $bmp.Height)
  $bmp.Dispose()
  exit 0
} catch {
  Write-Output ("ERR " + $_.Exception.Message)
  exit 1
}
