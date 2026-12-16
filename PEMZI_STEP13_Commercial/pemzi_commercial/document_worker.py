"""Local extraction subprocess. Time bound in parent; not an OS sandbox."""
import json,sys
from .documents import extract,MAX_FILE,DocumentError

def main():
    try:
        if sys.platform.startswith('linux'):
            import resource
            resource.setrlimit(resource.RLIMIT_AS,(768*1024*1024,768*1024*1024))
            resource.setrlimit(resource.RLIMIT_CPU,(25,25))
        raw=sys.stdin.buffer.read(MAX_FILE+1)
        out=extract(raw,sys.argv[1])
    except DocumentError as e:out={'error':str(e)[:600]}
    except Exception:out={'error':'Invalid or unsupported document; verify type and safety limits.'}
    sys.stdout.buffer.write(json.dumps(out,ensure_ascii=False,separators=(',',':')).encode('utf-8'))
if __name__=='__main__':main()
