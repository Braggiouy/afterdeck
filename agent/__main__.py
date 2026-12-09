"""Run the Afterdeck agent from the repository root:  python3 -m agent"""
import argparse
import json
import os
import plistlib
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.request

from . import __version__, network, tls
from .config import Store, load_config, new_token
from .macos import CommandError, StatsCollector, run
from .server import App, make_server

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WEB_DIR = os.path.join(ROOT, 'web')
NETWORK_CHECK_SECONDS = 10
LABEL = 'com.afterdeck.agent'
PLIST = os.path.expanduser('~/Library/LaunchAgents/%s.plist' % LABEL)


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))  # UDP connect sends no packet; it just picks the LAN route
        return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'
    finally:
        s.close()


def bonjour_name():
    """The Mac's .local name: keeps working when the router hands out a new IP."""
    try:
        return run(['scutil', '--get', 'LocalHostName']).strip() + '.local'
    except CommandError:
        return None


def install(home):
    """Start the agent at login (and restart it if it stops) with a launchd LaunchAgent."""
    log = os.path.join(home, 'agent.log')
    plist = {
        'Label': LABEL,
        'ProgramArguments': [sys.executable, '-m', 'agent'],
        'WorkingDirectory': ROOT,
        'EnvironmentVariables': {'AFTERDECK_HOME': home},
        'RunAtLoad': True,
        'KeepAlive': True,
        'StandardOutPath': log,
        'StandardErrorPath': log,
    }
    os.makedirs(os.path.dirname(PLIST), exist_ok=True)
    with open(PLIST, 'wb') as f:
        plistlib.dump(plist, f)
    domain = 'gui/%d' % os.getuid()
    subprocess.run(['launchctl', 'bootout', domain, PLIST], capture_output=True)
    subprocess.run(['launchctl', 'bootstrap', domain, PLIST], check=True)
    print('Installed: the agent now starts at login. Log: %s' % log)
    print('macOS will ask again for permissions, this time for %s.' % sys.executable)


def uninstall():
    subprocess.run(['launchctl', 'bootout', 'gui/%d' % os.getuid(), PLIST], capture_output=True)
    if os.path.exists(PLIST):
        os.remove(PLIST)
    print('Uninstalled the login agent.')


def notify(config, home, port, title, body):
    scheme, context = 'http', None
    if config['https']:
        scheme, context = 'https', ssl.create_default_context(cafile=os.path.join(home, 'tls', tls.CA_FILE))
    req = urllib.request.Request('%s://127.0.0.1:%d/api/notify' % (scheme, port), method='POST',
                                 data=json.dumps({'title': title, 'body': body, 'app': 'Mac'}).encode(),
                                 headers={'X-Token': config['token'], 'Content-Type': 'application/json'})
    try:
        urllib.request.urlopen(req, timeout=5, context=context).close()
    except OSError as e:
        sys.exit('Could not reach the agent on port %d: %s' % (port, e))


def trust(store, config, name):
    address = network.router_address()
    if not address:
        sys.exit('Not connected to a network.')
    trusted = config.setdefault('trusted_networks', [])
    if any(n.get('id') == address for n in trusted):
        return print('This network is already trusted.')
    trusted.append({'id': address, 'name': name or 'Network %d' % (len(trusted) + 1)})
    store.write('config.json', config)
    print('Trusted "%s" (router %s). The agent now listens only on trusted networks;' % (trusted[-1]['name'], address))
    print('restart it if it is running. To trust no network list, remove "trusted_networks" from %s.' % store.base_dir)


def rotate_token(store, config):
    config['token'] = new_token()
    store.write('config.json', config)
    print('New token: %s' % config['token'])
    print('Restart the agent, then open the new address on the iPad. The old one stops working.')


def serve_on_trusted_networks(app, config, host, port, tls_context):
    """Listen only while the Mac is on a trusted network; elsewhere the port is closed."""
    server = None
    while True:
        trusted = network.is_trusted(config)
        if trusted and server is None:
            try:
                server = make_server(app, host, port, tls_context)
            except OSError as e:
                print('Cannot listen on port %d: %s' % (port, e), flush=True)
            else:
                app.paused = False
                threading.Thread(target=server.serve_forever, daemon=True).start()
                print('On a trusted network: listening on port %d.' % port, flush=True)
        elif not trusted and server is not None:
            app.paused = True  # ends open connections and live streams too
            server.shutdown()
            server.server_close()
            server = None
            print('Not on a trusted network: paused, port %d closed.' % port, flush=True)
        time.sleep(NETWORK_CHECK_SECONDS)


def main():
    parser = argparse.ArgumentParser(description='Afterdeck Mac agent')
    parser.add_argument('--host', default='0.0.0.0', help='address to listen on (default: all)')
    parser.add_argument('--port', type=int, help='port (default: from config.json, 8765)')
    parser.add_argument('--verbose', action='store_true', help='log every request')
    parser.add_argument('--install', action='store_true', help='start the agent automatically at login')
    parser.add_argument('--uninstall', action='store_true', help='stop starting the agent at login')
    parser.add_argument('--notify', metavar='TITLE', help='show a notification on the iPad (the agent must be running)')
    parser.add_argument('--body', default='', help='text under the --notify title')
    parser.add_argument('--trust', nargs='?', const='', metavar='NAME',
                        help='listen only on trusted networks, and trust the current one')
    parser.add_argument('--new-token', action='store_true', help='replace the token, e.g. if someone else has seen it')
    args = parser.parse_args()

    home = os.environ.get('AFTERDECK_HOME') or os.path.expanduser('~/.afterdeck')
    if args.install:
        return install(home)
    if args.uninstall:
        return uninstall()

    store = Store(home)
    config = load_config(store)
    if args.notify:
        return notify(config, home, args.port or config['port'], args.notify, args.body)
    if args.trust is not None:
        return trust(store, config, args.trust)
    if args.new_token:
        return rotate_token(store, config)
    with open(os.path.join(HERE, 'templates.json'), encoding='utf-8') as f:
        templates = json.load(f)

    stats = StatsCollector()
    stats.start()
    app = App(config, store, stats, WEB_DIR, templates, verbose=args.verbose)
    port = args.port or config['port']
    name = bonjour_name()
    ip = lan_ip()
    hosts = [h for h in (name, ip) if h and h != '127.0.0.1']
    main_host = hosts[0] if hosts else '127.0.0.1'
    tls_context = None
    if config['https']:
        try:
            tls_context = tls.context(os.path.join(home, 'tls'), hosts + ['127.0.0.1', 'localhost'], main_host)
        except (CommandError, OSError) as e:
            sys.exit('Cannot set up HTTPS: %s' % e)
    server = None
    if not config.get('trusted_networks'):
        try:
            server = make_server(app, args.host, port, tls_context)
        except OSError as e:
            sys.exit('Cannot listen on port %d: %s' % (port, e))

    scheme = 'https' if tls_context else 'http'
    print('Afterdeck agent %s\n' % __version__)
    if tls_context:
        print('  Once per iPad, to trust this Mac: in Safari open\n')
        print('      https://%s:%d/setup.html\n' % (main_host, port))
        print('  tap Continue at the warning, and install the certificate it offers.\n')
    print('  Then on the iPad, open Safari and go to:\n')
    if name:
        print('      %s://%s:%d/?t=%s     (recommended: survives IP changes)' % (scheme, name, port, config['token']))
    print('      %s://%s:%d/?t=%s\n' % (scheme, ip, port, config['token']))
    print('  then Share > Add to Home Screen.')
    print('  Config and layout: %s' % home)
    if server is None:
        print('  Trusted networks: %s' % ', '.join(n.get('name', '?') for n in config['trusted_networks']))
    else:
        print('  Listening on every network: run with --trust to limit it to yours.')
    print('  Press Ctrl+C to stop.\n', flush=True)
    try:
        if server is None:
            serve_on_trusted_networks(app, config, args.host, port, tls_context)
        else:
            server.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped.')


if __name__ == '__main__':
    main()
