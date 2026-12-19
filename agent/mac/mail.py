"""Apple Mail through JavaScript for Automation: the unread messages in its inboxes, and opening one."""
import json
from urllib.parse import quote

from ..process import run
from .script import jxa

# Checks Mail is running first, so polling never launches it. Inbox messages come newest first.
UNREAD_SCRIPT = '''
function run(argv) {
  const Mail = Application('Mail');
  if (!Mail.running()) return JSON.stringify({ running: false });
  const accounts = Mail.inbox.mailboxes().map(b => ({ name: b.account().name(), unread: b.unreadCount() }));
  const unread = Mail.inbox.messages.whose({ readStatus: false });
  const latest = [];
  for (let i = 0; i < Math.min(unread.length, Number(argv[0])); i++) {
    const m = unread[i];
    latest.push({ id: m.messageId(), sender: m.sender(), subject: m.subject() || '',
                  account: m.mailbox().account().name(), at: m.dateReceived().getTime() / 1000 });
  }
  return JSON.stringify({ running: true, accounts: accounts, latest: latest });
}
'''


def unread(limit):
    """{'running', 'accounts': [{'name', 'unread'}], 'latest': [{'id', 'sender', 'subject', 'account', 'at'}]}."""
    return json.loads(jxa(UNREAD_SCRIPT, limit, timeout=20))


def open_message(message_id):
    run(['open', 'message://' + quote('<%s>' % message_id, safe='@')])
