"""Windows PowerShell 5.1, which every Windows 10 and 11 has. Untrusted text travels as JSON on standard input, read
into $argv, and never inside the script."""
import base64
import json

from ..process import run

PRELUDE = '''
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.Encoding]::UTF8
[Console]::OutputEncoding = [Text.Encoding]::UTF8
# Windows PowerShell 5.1 hands a JSON array on as one object, so plain assignment keeps it an array.
$argv = [Console]::In.ReadToEnd() | ConvertFrom-Json
'''


def powershell(script, *args, timeout=20):
    encoded = base64.b64encode((PRELUDE + script).encode('utf-16-le')).decode()
    return run(['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', encoded],
               timeout, input=json.dumps(list(args)), encoding='utf-8').strip()
