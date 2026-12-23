import os, time, shutil

def clean_dir(path, older_than=3600):
    now = time.time()
    if not os.path.isdir(path):
        return 0
    removed = 0
    for name in os.listdir(path):
        fp = os.path.join(path, name)
        try:
            if now - os.path.getmtime(fp) > older_than:
                if os.path.isdir(fp):
                    shutil.rmtree(fp, ignore_errors=True)
                else:
                    os.remove(fp)
                removed += 1
        except OSError:
            pass
    return removed

def human_size(n):
    b = float(n)
    for u in ("B", "KB", "MB", "GB"):
        if b < 1024:
            return f"{b:.1f}{u}"
        b /= 1024
    return f"{b:.1f}TB"
