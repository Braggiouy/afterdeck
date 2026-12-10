"""HTTPS for the iPad: a certificate authority made on this Mac, installed once on the iPad as a profile.

iOS 9 trusts an installed root certificate straight away and speaks TLS 1.2 with ECDHE and AES-GCM.
The authority's key is deleted as soon as it has signed the Mac's certificate, so the root the iPad trusts
can never sign anything else: a stolen copy of ~/.afterdeck cannot be used to impersonate other websites.
"""
import os
import shutil
import ssl
import tempfile

from . import host
from .process import run

CA_FILE = 'afterdeck-ca.pem'
CERT_FILE = 'server.pem'
KEY_FILE = 'server.key'
DAYS = 3650  # iOS 9 has no maximum certificate lifetime; a new one means installing a new profile

CA_EXTENSIONS = 'basicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n'
SERVER_EXTENSIONS = ('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n'
                     'extendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n'
                     'subjectAltName=%s\n')


def _openssl(*args):
    run([host.system.openssl()] + list(args), timeout=60)


def subject_alt_names(names):
    return ','.join(('IP:' if n.replace('.', '').isdigit() else 'DNS:') + n for n in names)


def create(folder, names, label):
    """Make the authority and the Mac's certificate for these host names and IP addresses."""
    work = tempfile.mkdtemp()
    try:
        def path(name):
            return os.path.join(work, name)

        with open(path('ca.ext'), 'w') as f:
            f.write(CA_EXTENSIONS)
        with open(path('server.ext'), 'w') as f:
            f.write(SERVER_EXTENSIONS % subject_alt_names(names))
        # One step at a time, with an extensions file: works with both macOS's LibreSSL and Homebrew's OpenSSL.
        _openssl('genrsa', '-out', path('ca.key'), '2048')
        _openssl('req', '-new', '-key', path('ca.key'), '-subj', '/CN=Afterdeck (%s)' % label, '-out', path('ca.csr'))
        _openssl('x509', '-req', '-in', path('ca.csr'), '-signkey', path('ca.key'), '-days', str(DAYS), '-sha256',
                 '-extfile', path('ca.ext'), '-out', path(CA_FILE))
        _openssl('genrsa', '-out', path(KEY_FILE), '2048')
        _openssl('req', '-new', '-key', path(KEY_FILE), '-subj', '/CN=%s' % names[0], '-out', path('server.csr'))
        _openssl('x509', '-req', '-in', path('server.csr'), '-CA', path(CA_FILE), '-CAkey', path('ca.key'),
                 '-set_serial', '0x' + os.urandom(16).hex(), '-days', str(DAYS), '-sha256',
                 '-extfile', path('server.ext'), '-out', path(CERT_FILE))
        os.makedirs(folder, mode=0o700, exist_ok=True)
        for name in (CA_FILE, CERT_FILE, KEY_FILE):
            os.chmod(path(name), 0o600)
            shutil.move(path(name), os.path.join(folder, name))
    finally:
        shutil.rmtree(work)  # takes the authority's key with it


def context(folder, names, label):
    """A server TLS context, creating the certificates on first use."""
    if not os.path.exists(os.path.join(folder, KEY_FILE)):
        create(folder, names, label)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(os.path.join(folder, CERT_FILE), os.path.join(folder, KEY_FILE))
    return ctx


def ca_certificate(folder):
    """The root certificate in DER form, which iOS offers to install as a profile."""
    with open(os.path.join(folder, CA_FILE), encoding='ascii') as f:
        return ssl.PEM_cert_to_DER_cert(f.read())
