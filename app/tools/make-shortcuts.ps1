# Makes the desktop icon, and the sign-in shortcut if you said yes.
# -Startup keep (used by Install Hub) leaves the sign-in shortcut as it is.
param([string]$Startup = "N")
$app = Split-Path -Parent $PSScriptRoot
$pyw = Join-Path $app ".venv\Scripts\pythonw.exe"
$run = Join-Path $app "run.py"
$ico = Join-Path $app "plate-pulse.ico"
$shell = New-Object -ComObject WScript.Shell

$desk = Join-Path ([Environment]::GetFolderPath("Desktop")) "Plate & Pulse.lnk"
$s = $shell.CreateShortcut($desk)
$s.TargetPath = $pyw
$s.Arguments = "`"$run`" --open"
$s.WorkingDirectory = $app
$s.IconLocation = $ico
$s.Description = "Plate & Pulse"
$s.Save()
Write-Host "Desktop icon made."

$start = Join-Path ([Environment]::GetFolderPath("Startup")) "Plate & Pulse.lnk"
if ($Startup -eq "keep") {
  # Leave the sign-in shortcut as it is.
} elseif ($Startup -match "^[Yy]") {
  $t = $shell.CreateShortcut($start)
  $t.TargetPath = $pyw
  $t.Arguments = "`"$run`""
  $t.WorkingDirectory = $app
  $t.IconLocation = $ico
  $t.Save()
  Write-Host "Plate & Pulse will start when you sign in."
} elseif (Test-Path $start) {
  Remove-Item $start
}
