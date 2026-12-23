class BotError(Exception):
    pass

class DownloadFailed(BotError):
    pass

class UnsupportedSource(DownloadFailed):
    pass

class GeoRestricted(DownloadFailed):
    pass

class AgeRestricted(DownloadFailed):
    pass
