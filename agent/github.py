"""Your open pull requests and review requests, through the GitHub CLI (gh) and its own sign-in."""
import json
import shutil

from . import host
from .errors import ActionError, CommandError
from .process import run

# launchd starts the agent with a minimal PATH, so look in Homebrew's folders too.
GH_PATHS = ('/opt/homebrew/bin/gh', '/usr/local/bin/gh')

QUERY = '''
fragment pr on PullRequest {
  number title url isDraft
  repository { nameWithOwner }
  commits(last: 1) { nodes { commit { statusCheckRollup { state } } } }
}
query {
  mine: search(query: "is:pr is:open archived:false author:@me sort:updated-desc", type: ISSUE, first: 20) {
    nodes { ...pr }
  }
  review: search(query: "is:pr is:open archived:false review-requested:@me sort:updated-desc", type: ISSUE, first: 20) {
    nodes { ...pr }
  }
}
'''

# GitHub's rollup states, reduced to what the widget shows
CHECKS = {'SUCCESS': 'success', 'FAILURE': 'failure', 'ERROR': 'failure', 'PENDING': 'pending', 'EXPECTED': 'pending'}


def _gh():
    path = shutil.which('gh') or next((p for p in GH_PATHS if shutil.which(p)), None)
    if not path:
        raise ActionError('Install the GitHub CLI (cli.github.com), then run gh auth login')
    return path


def _pull(node):
    commits = node.get('commits', {}).get('nodes') or [{}]
    rollup = (commits[0].get('commit') or {}).get('statusCheckRollup') or {}
    return {
        'repo': node['repository']['nameWithOwner'],
        'number': node['number'],
        'title': node['title'],
        'url': node['url'],
        'draft': node.get('isDraft', False),
        'checks': CHECKS.get(rollup.get('state')),
    }


def parse(text):
    data = json.loads(text)['data']
    return {key: [_pull(n) for n in data[key]['nodes'] if n] for key in ('mine', 'review')}


def get_pulls():
    try:
        out = run([_gh(), 'api', 'graphql', '-f', 'query=' + QUERY], timeout=20)
    except CommandError as e:
        if 'auth login' in str(e):
            raise ActionError('Sign in to GitHub first: run gh auth login on the %s' % host.NAME)
        raise
    return parse(out)
