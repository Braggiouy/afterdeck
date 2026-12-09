"""Live updates over server-sent events: one watcher polls each Mac source while someone listens and pushes only changes."""
import json
import queue
import threading
import time


class Hub:
    def __init__(self):
        self.sources = {}  # topic -> (fetch, seconds or a function of the last data)
        self.last = {}  # topic -> last JSON sent
        self.due = {}
        self.listeners = []  # (topics, queue)
        self.lock = threading.Lock()
        self.thread = None

    def add(self, topic, fetch, interval):
        self.sources[topic] = (fetch, interval)

    def subscribe(self, topics):
        q = queue.Queue()
        with self.lock:
            self.listeners.append((set(topics), q))
            for topic in topics:
                if topic in self.last:
                    q.put((topic, self.last[topic]))
                self.due[topic] = 0
            if not self.thread:
                self.thread = threading.Thread(target=self._run, name='live', daemon=True)
                self.thread.start()
        return q

    def unsubscribe(self, q):
        with self.lock:
            self.listeners = [l for l in self.listeners if l[1] is not q]

    def poke(self, topic):
        """Refresh a topic now, e.g. right after a command changed it."""
        self.due[topic] = 0

    def publish(self, topic, data):
        text = json.dumps(data)
        with self.lock:
            if self.last.get(topic) == text:
                return
            self.last[topic] = text
            for topics, q in self.listeners:
                if topic in topics:
                    q.put((topic, text))

    def _run(self):
        while True:
            with self.lock:
                watched = set().union(*(l[0] for l in self.listeners))
            now = time.time()
            for topic in watched:
                source = self.sources.get(topic)
                if not source or self.due.get(topic, 0) > now:
                    continue
                fetch, interval = source
                try:
                    data = fetch()
                except Exception as e:  # the watcher thread must survive any failing source
                    data = {'error': str(e)}
                self.due[topic] = time.time() + (interval(data) if callable(interval) else interval)
                self.publish(topic, data)
            time.sleep(0.1)
