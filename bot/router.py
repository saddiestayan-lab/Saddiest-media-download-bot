class Router:
    def __init__(self):
        self.commands = {}
    def command(self, name):
        def deco(fn):
            self.commands[name] = fn
            return fn
        return deco
    def get(self, name):
        return self.commands.get(name)
ROUTER = Router()
