"""Live updates over server-sent events: one watcher polls each Mac source while someone listens and pushes only changes."""
import json
import queue
import threading
import time

from .errors import described

IN_FLIGHT = float('inf')  # a topic's due time while it is being fetched


class Hub:
    def __init__(self):
        self.sources = {}  # topic -> (fetch, seconds or a function of the last data, permission to listen)
        self.last = {}  # topic -> last JSON sent
        self.due = {}
        self.listeners = []  # (topics, queue)
        self.lock = threading.Lock()
        self.wake = threading.Condition(self.lock)  # notified when a topic is subscribed or poked
        self.thread = None

    def add(self, topic, fetch, interval, permission=None):
        self.sources[topic] = (fetch, interval, permission)

    def allowed(self, topics, permissions):
        """The known topics among these that the permissions let the iPad listen to."""
        return [t for t in topics if t in self.sources and permissions.get(self.sources[t][2])]

    def subscribe(self, topics):
        q = queue.Queue()
        with self.lock:
            self.listeners.append((set(topics), q))
            for topic in topics:
                if topic in self.last:
                    q.put((topic, self.last[topic]))
                self.due[topic] = 0
            self.wake.notify()
            if not self.thread:
                self.thread = threading.Thread(target=self._run, name='live', daemon=True)
                self.thread.start()
        return q

    def unsubscribe(self, q):
        with self.lock:
            self.listeners = [l for l in self.listeners if l[1] is not q]

    def poke(self, topic):
        """Refresh a topic now, e.g. right after a command changed it."""
        with self.lock:
            self.due[topic] = 0
            self.wake.notify()

    def publish(self, topic, data):
        text = json.dumps(data)
        with self.lock:
            if self.last.get(topic) == text:
                return
            self.last[topic] = text
            for topics, q in self.listeners:
                if topic in topics:
                    q.put((topic, text))

    def _watched(self):
        return [t for t in set().union(*(l[0] for l in self.listeners)) if t in self.sources]

    def _run(self):
        while True:
            with self.lock:
                # Sleep until a watched topic is due, or until subscribe() or poke() says so; with nobody listening, until then.
                while True:
                    watched = self._watched()
                    wait = min((self.due.get(t, 0) for t in watched), default=None)
                    if wait is not None and wait <= time.time():
                        break
                    self.wake.wait(None if wait is None else wait - time.time())
            now = time.time()
            for topic in watched:
                if self.due.get(topic, 0) > now:
                    continue
                fetch, interval, _ = self.sources[topic]
                with self.lock:
                    self.due[topic] = IN_FLIGHT  # poke() sets it back to 0 if the fetch may read the old state
                try:
                    data = fetch()
                except Exception as e:  # the watcher thread must survive any failing source
                    data = described(e)
                with self.lock:
                    if self.due[topic] == IN_FLIGHT:
                        self.due[topic] = time.time() + (interval(data) if callable(interval) else interval)
                self.publish(topic, data)
