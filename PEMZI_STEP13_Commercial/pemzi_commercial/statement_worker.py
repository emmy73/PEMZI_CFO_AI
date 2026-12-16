"""Static workbook-only subprocess, bounded by parent; not an OS sandbox."""
import sys,json
from .statement_static import read_static,MAX_FILE,DocumentError,MAX_STATIC_BYTES

def main():
    try:
        if sys.platform.startswith('linux'):
            import resource
            resource.setrlimit(resource.RLIMIT_AS,(768*1024*1024,768*1024*1024));resource.setrlimit(resource.RLIMIT_CPU,(25,25))
        result=read_static(sys.stdin.buffer.read(MAX_FILE+1),sys.argv[1]); out=json.dumps(result,ensure_ascii=False,separators=(',',':')).encode()
        if len(out)>MAX_STATIC_BYTES:raise DocumentError('Static evidence exceeds review budget; split source.')
    except DocumentError as e:out=json.dumps({'error':str(e)}).encode()
    except Exception:out=b'{"error":"Static extraction failed."}'
    sys.stdout.buffer.write(out)
if __name__=='__main__':main()
