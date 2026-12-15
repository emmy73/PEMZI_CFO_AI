"""Local operator only: existing-store preflight, status, guarded start and backup.
Never generates a key, resets a database, or opens a non-loopback service.
"""
import argparse,os,sys,socket,sqlite3,json,hashlib,datetime
from pathlib import Path
from contextlib import closing
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from pemzi_commercial.core import Commercial
from pemzi_commercial.cli import paths
from pemzi_security.core import key_file

def get_store():
    key=os.environ.get('PEMZI_COMMERCIAL_KEY_FILE')
    if not key:raise ValueError('Set existing PEMZI_COMMERCIAL_KEY_FILE')
    root,key=paths(argparse.Namespace(root=os.environ.get('PEMZI_COMMERCIAL_ROOT',str(ROOT/'outputs'/'commercial')),key_file=key,cmd='existing'))
    if not (root/'security.sqlite3').is_file() or not key.is_file():raise ValueError('Existing store and original key required; no new store created')
    return root,key,Commercial(root,key_file(key))

def active_ports():
    out=[]
    for port in range(8501,8510):
        with socket.socket() as s:
            s.settimeout(.2)
            if s.connect_ex(('127.0.0.1',port))==0:out.append(port)
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__);sp=p.add_subparsers(dest='cmd',required=True);sp.add_parser('preflight');sp.add_parser('serve');a=sp.add_parser('account-status');a.add_argument('username');b=sp.add_parser('backup');b.add_argument('directory');args=p.parse_args()
    try:
        ports=active_ports()
        if args.cmd in ('serve','backup') and ports:raise ValueError('Stop services on ports 8501–8509 first: '+str(ports))
        root,key,g=get_store();anchor=g.verify_audit()
        if args.cmd=='account-status':
            with g.db() as db:
                u=db.execute('SELECT username,tenant,project,role,enabled FROM users WHERE username=?',(args.username,)).fetchone();a=db.execute('SELECT failures,locked_until FROM attempts WHERE username=?',(args.username,)).fetchone()
            if u is None:raise ValueError('Account not found')
            print(json.dumps(dict(u)|{'failed_attempts':a['failures'] if a else 0,'locked':bool(a and a['locked_until']>g.clock())},indent=2))
        elif args.cmd=='preflight':
            with g.db() as db:ok=db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';n=db.execute('SELECT count(*) FROM users WHERE enabled=1').fetchone()[0]
            print(json.dumps({'sqlite_integrity':ok,'audit_verified':True,'audit_events':anchor['seq'],'enabled_accounts':n,'detected_loopback_ports':ports,'local_start_ready':ok and n>0 and not ports,'production_authorized':False},indent=2));return int(not(ok and n>0 and not ports))
        elif args.cmd=='serve':
            from pemzi_commercial.web import create_app
            import uvicorn
            uvicorn.run(create_app(g),host='127.0.0.1',port=8509,workers=1,proxy_headers=False,access_log=False)
        else:
            dest=Path(args.directory).expanduser().resolve();repo=next((p for p in (ROOT,*ROOT.parents) if (p/'.git').exists()),ROOT)
            if dest.is_relative_to(repo) or dest.is_relative_to(root) or dest==key.parent:raise ValueError('Backup directory must be external, separate from runtime, repo and key directory')
            dest.mkdir(parents=True,exist_ok=True);folder=dest/('pemzi14-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));folder.mkdir();target=folder/'security.sqlite3'
            with closing(sqlite3.connect(g.path)) as src,closing(sqlite3.connect(target)) as dst:
                src.backup(dst)
                if dst.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise RuntimeError('Backup integrity failed')
            restored=Commercial(folder,key_file(key));restored.verify_audit(anchor);actual=restored.verify_audit();assert actual==anchor
            (folder/'audit-anchor.json').write_text(json.dumps(actual,indent=2));(folder/'backup-sha256.txt').write_text(hashlib.sha256(target.read_bytes()).hexdigest()+'  security.sqlite3\n')
            print('Backup verified; key not copied. Never serve this backup directly; restore to isolated storage and revoke sessions. Protect metadata and separately retain anchor.')
            print(str(folder))
        return 0
    except ValueError as e:print(str(e),file=sys.stderr);return 1
    except Exception as e:print(f'Operator check failed ({type(e).__name__}); no secrets printed.',file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
