class SaddiestError(Exception):
    pass

class RateLimitError(SaddiestError):
    def __init__(self, window="minute"):
        self.window = window
        super().__init__(f"rate_limit:{window}")

class UnsupportedError(SaddiestError):
    pass

class PrivateVideoError(SaddiestError):
    pass

class TooLongError(SaddiestError):
    pass

class UploadError(SaddiestError):
    pass

class TimeoutError(SaddiestError):
    pass
