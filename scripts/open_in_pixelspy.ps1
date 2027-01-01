# Harness launcher: the OS-level "open image in PixelSpy" script.
# PyCharm timing configuration: a Shell Script run configuration that
# runs this script (no debugger; pydevd would distort startup).
# PyCharm debug configuration: normal Python configuration plus a
# "before launch" external tool writing epoch-ms to a file named by
# PIXELSPY_T0_FILE in the configuration environment.
# t0 is taken here, outside Python, immediately before launching.
# Usage (dev):      .\open_in_pixelspy.ps1 -Image C:\path\to\image.jpg
# Usage (packaged): .\open_in_pixelspy.ps1 -Image C:\path\to\image.jpg -Exe C:\path\to\PixelSpy.exe
param(
    [Parameter(Mandatory = $true)][string]$Image,
    [string]$Exe,
    [string]$Python = ".venv\Scripts\python.exe",
    [string]$Entry = "scripts\pixelspy.py"
)
$env:PIXELSPY_STARTUP_PROFILE = "1"
$env:PIXELSPY_T0_EPOCH_MS = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
if ($Exe) {
    # GUI-subsystem exe: & would return immediately; wait for exit so
    # repeated harness launches are sequential and profile JSON exists.
    Start-Process -FilePath $Exe -ArgumentList $Image -Wait
} else {
    & $Python $Entry $Image
}
