import requests

class Queue:
    def __init__(self, url, token):
        self.url = url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {token}"}

    def _cmd(self, *args):
        r = requests.post(
            self.url,
            headers=self.headers,
            json={"command": list(args)},
            timeout=10
        )
        return r.json()

    def push(self, key, value):
        return self._cmd("RPUSH", key, value)

    def pop(self, key):
        return self._cmd("LPOP", key)

    def set(self, key, value, ex=3600):
        return self._cmd("SET", key, value, "EX", ex)

    def get(self, key):
        return self._cmd("GET", key)
