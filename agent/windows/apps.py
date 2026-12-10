"""Apps on the PC: the ones with a window, force quitting them, and their icons."""
import json
import os
import signal

from ..errors import ActionError
from .script import powershell

# The name shown is the program's own description ("Google Chrome" rather than chrome) when it has one.
LIST = '''
$apps = Get-Process | Where-Object { $_.MainWindowHandle -ne 0 } | ForEach-Object {
  $name = $_.ProcessName
  try { if ($_.MainModule.FileVersionInfo.FileDescription) { $name = $_.MainModule.FileVersionInfo.FileDescription } } catch {}
  @{ pid = $_.Id; name = $name; app = $_.ProcessName }
}
ConvertTo-Json -InputObject @($apps) -Compress
'''

# The app's .exe from a running process or a Start menu shortcut, drawn at the size asked for.
ICON = '''
Add-Type -AssemblyName System.Drawing
$path = (Get-Process -Name $argv[0] -ErrorAction SilentlyContinue | Where-Object { $_.Path } | Select-Object -First 1).Path
if (-not $path) {
  $menus = "$env:ProgramData\\Microsoft\\Windows\\Start Menu\\Programs", "$env:APPDATA\\Microsoft\\Windows\\Start Menu\\Programs"
  $link = Get-ChildItem $menus -Recurse -Filter ($argv[0] + '.lnk') -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($link) { $path = (New-Object -ComObject WScript.Shell).CreateShortcut($link.FullName).TargetPath }
}
if (-not $path -or -not (Test-Path $path)) { [Console]::Error.WriteLine('No app named ' + $argv[0]); exit 1 }
$size = [int]$argv[2]
$bitmap = New-Object Drawing.Bitmap $size, $size
$graphics = [Drawing.Graphics]::FromImage($bitmap)
$graphics.InterpolationMode = 'HighQualityBicubic'
$graphics.DrawImage([Drawing.Icon]::ExtractAssociatedIcon($path).ToBitmap(), 0, 0, $size, $size)
$graphics.Dispose()
$bitmap.Save($argv[1], [Drawing.Imaging.ImageFormat]::Png)
'''


def render_icon(name, path, size):
    """Write the app's icon to path as a size x size PNG."""
    if not name or '/' in name or '\\' in name or name.startswith('.'):
        raise ActionError('Bad app name')
    powershell(ICON, name, path, size)


def list_apps():
    apps = [{'pid': a['pid'], 'name': a['name'], 'app': a['app']} for a in json.loads(powershell(LIST) or '[]')]
    apps.sort(key=lambda a: a['name'].lower())
    return apps


def kill(pid):
    os.kill(pid, signal.SIGTERM)  # on Windows this is TerminateProcess, which can't be ignored
