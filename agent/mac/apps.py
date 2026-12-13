"""Apps on the Mac: the ones running, force quitting them, and their icons."""
import os
import signal

from ..errors import ActionError, NotFound
from ..process import run
from .script import jxa, osascript

APP_DIRS = ['/Applications', '/Applications/Utilities', '/System/Applications', '/System/Applications/Utilities',
            os.path.expanduser('~/Applications'), '/System/Library/CoreServices']

# NSWorkspace renders every kind of app icon (icns or asset catalog) at the size we ask for.
# Symlinked apps (Safari) are resolved first, or the icon gets an alias arrow.
RENDER_SCRIPT = '''
ObjC.import('AppKit');
function run(argv) {
  var size = Number(argv[2]);
  var img = $.NSWorkspace.sharedWorkspace.iconForFile(argv[0]);
  var rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(null, size, size, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
  $.NSGraphicsContext.saveGraphicsState;
  $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
  img.drawInRectFromRectOperationFraction($.NSMakeRect(0, 0, size, size), $.NSZeroRect, $.NSCompositingOperationCopy, 1.0);
  $.NSGraphicsContext.restoreGraphicsState;
  rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $()).writeToFileAtomically(argv[1], true);
}
'''

def find_app(name):
    if not name or '/' in name or name.startswith('.'):
        raise ActionError('Bad app name')
    for folder in APP_DIRS:
        path = os.path.join(folder, name + '.app')
        if os.path.isdir(path):
            return path
    # Spotlight finds apps installed anywhere else.
    for path in run(['mdfind', '-name', name + '.app']).splitlines():
        if path.endswith('/' + name + '.app') and os.path.isdir(path):
            return path
    raise NotFound('No app named {name}', name=name)


def render_icon(name, path, size):
    """Write the app's icon to path as a size x size PNG."""
    jxa(RENDER_SCRIPT, os.path.realpath(find_app(name)), path, size)


APPS_SCRIPT = '''
tell application "System Events"
  set ids to unix id of every process whose background only is false
  set names to name of every process whose background only is false
  set paths to POSIX path of application file of every process whose background only is false
end tell
set out to ""
repeat with i from 1 to count of ids
  set out to out & (item i of ids) & tab & (item i of names) & tab & (item i of paths) & linefeed
end repeat
return out
'''


def list_apps():
    apps = []
    for line in osascript(APPS_SCRIPT).splitlines():
        pid, name, path = (line.split('\t') + ['', ''])[:3]
        if pid.isdigit() and name:
            # The bundle name finds the app's icon; the process name can differ ("Code" for VS Code).
            bundle = os.path.basename(path.rstrip('/'))
            apps.append({'pid': int(pid), 'name': name, 'app': bundle[:-4] if bundle.endswith('.app') else name})
    apps.sort(key=lambda a: a['name'].lower())
    return apps


def kill(pid):
    os.kill(pid, signal.SIGKILL)
