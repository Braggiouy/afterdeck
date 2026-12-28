"""Now Playing from Windows' media controls, the ones in the taskbar's media flyout: any player that shows there
works (Spotify, Media Player, a browser tab...). Players have no volume of their own here, so it is the PC's."""
import json
import os
import time

from ..errors import ActionError
from . import system
from .script import powershell

# Opens the current media session; WinRT's async calls are awaited through .NET's AsTask.
SESSION = '''
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Await($operation, [Type]$type) {
  $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
  $task.Wait(-1) | Out-Null
  $task.Result
}
$control = 'Windows.Media.Control.GlobalSystemMediaTransportControlsSession'
$managerType = [Type]($control + 'Manager, Windows.Media.Control, ContentType = WindowsRuntime')
$propertiesType = [Type]($control + 'MediaProperties, Windows.Media.Control, ContentType = WindowsRuntime')
$session = (Await ($managerType::RequestAsync()) $managerType).GetCurrentSession()
if (-not $session) { '{"status": "Closed"}'; exit }
'''

STATUS = SESSION + '''
$media = Await ($session.TryGetMediaPropertiesAsync()) $propertiesType
$time = $session.GetTimelineProperties()
@{ app = $session.SourceAppUserModelId; status = [string]$session.GetPlaybackInfo().PlaybackStatus; title = $media.Title;
   artist = $media.Artist; album = $media.AlbumTitle; duration = $time.EndTime.TotalSeconds;
   position = $time.Position.TotalSeconds; updated = $time.LastUpdatedTime.ToUnixTimeMilliseconds() } | ConvertTo-Json -Compress
'''

COMMAND = SESSION + '''
$calls = @{ playpause = 'TryTogglePlayPauseAsync'; next = 'TrySkipNextAsync'; previous = 'TrySkipPreviousAsync' }
Await ($session.($calls[$argv[0]]).Invoke()) ([bool]) | Out-Null
'''

ART = SESSION + '''
$media = Await ($session.TryGetMediaPropertiesAsync()) $propertiesType
if (-not $media.Thumbnail) { [Console]::Error.WriteLine('No artwork'); exit 1 }
$streamType = [Type]'Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows.Storage.Streams, ContentType = WindowsRuntime'
$stream = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead((Await ($media.Thumbnail.OpenReadAsync()) $streamType))
$file = [IO.File]::Create($argv[0])
$stream.CopyTo($file)
$file.Close()
'''

STATES = {'Playing': 'playing', 'Paused': 'paused', 'Closed': 'closed'}
PLAYERS = {'spotify': 'Spotify', 'zunemusic': 'Media Player', 'applemusic': 'Apple Music', 'chrome': 'Chrome',
           'msedge': 'Edge', 'firefox': 'Firefox'}
COMMANDS = ('playpause', 'next', 'previous')

_music = {'art': None, 'art_key': None, 'data': None}


def player_name(app_id):
    """A readable name from the session's app id, e.g. 'Spotify.exe' or 'Microsoft.ZuneMusic_8wekyb3d8bbwe!Microsoft.ZuneMusic'."""
    lowered = app_id.lower()
    for key, name in PLAYERS.items():
        if key in lowered:
            return name
    return app_id.split('!')[0].split('_')[0].replace('.exe', '') or 'Media'


def parse_status(text, now_ms):
    info = json.loads(text)
    state = STATES.get(info['status'], 'stopped')
    if state in ('closed', 'stopped'):
        return {'state': state, 'player': player_name(info.get('app') or '')}
    position = info['position']
    if state == 'playing':  # Windows gives the position as of its last update
        position += max(0, now_ms - info['updated']) / 1000.0
    return {'player': player_name(info['app']), 'state': state, 'title': info['title'] or '', 'artist': info['artist'] or '',
            'album': info['album'] or '', 'duration': info['duration'], 'position': min(position, info['duration'] or position)}


def status():
    result = parse_status(powershell(STATUS), time.time() * 1000)
    if 'title' in result:
        result['volume'] = system.get_volume()['level']
        _music['art'] = (result['player'], result['title'], result['artist'], result['album'])
    return result


def command(name, volume=None, player=None):
    if name == 'volume':
        system.set_volume(volume)
    elif name in COMMANDS:
        powershell(COMMAND, name)
    else:
        raise ActionError('Unknown music command')


def art(cache_dir):
    if not _music['art']:
        raise ActionError('No artwork')
    if _music['art_key'] != _music['art']:
        path = os.path.join(cache_dir, 'music-art')
        powershell(ART, path)
        with open(path, 'rb') as f:
            _music.update(art_key=_music['art'], data=f.read())
    return _music['data']
