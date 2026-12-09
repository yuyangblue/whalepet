param(
  [Parameter(Mandatory=$true)][string]$Path,
  [Parameter(Mandatory=$true)][string]$Out
)
# Windows.Media.Ocr via WinRT. Must run under Windows PowerShell 5.1:
# pwsh 7 throws "Operation is not supported on this platform" on WinRT reflection.
# ASCII only: Windows PowerShell 5.1 reads .ps1 as ANSI by default.
# Text is written to -Out as UTF-8 because console output comes back as ANSI/GBK.
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq "AsTask" -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq "IAsyncOperation``1" })[0]
function Await($op, $t) {
  $m = $asTask.MakeGenericMethod($t)
  $task = $m.Invoke($null, @($op))
  $task.Wait(-1) | Out-Null
  $task.Result
}
try {
  [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
  [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
  [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
  $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Path)) ([Windows.Storage.StorageFile])
  $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
  $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
  $bmp = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
  $eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
  if ($null -eq $eng) {
    [IO.File]::WriteAllText($Out, "ERR no-ocr-engine", [Text.UTF8Encoding]::new($false))
    Write-Output "ERR no-ocr-engine"
    exit 2
  }
  $res = Await ($eng.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
  $tag = $eng.RecognizerLanguage.LanguageTag
  [IO.File]::WriteAllText($Out, "LANG " + $tag + "`n" + $res.Text, [Text.UTF8Encoding]::new($false))
  Write-Output "OK"
} catch {
  [IO.File]::WriteAllText($Out, "ERR " + $_.Exception.Message, [Text.UTF8Encoding]::new($false))
  Write-Output ("ERR " + $_.Exception.Message)
  exit 1
}
