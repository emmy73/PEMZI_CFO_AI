"""Trusted local OS operator console. No credentials in arguments or output."""
import argparse,getpass,json,os,sys
from pathlib import Path
from .core import Gateway,key_file,ROLES

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--root',default='outputs/security'); p.add_argument('--key-file',default=os.getenv('PEMZI_SECURITY_KEY_FILE')); sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('init'); u=sub.add_parser('provision'); u.add_argument('username'); u.add_argument('tenant'); u.add_argument('project'); u.add_argument('role',choices=ROLES)
    d=sub.add_parser('disable'); d.add_argument('username')
    for name in ('halt','unhalt'):
        h=sub.add_parser(name); h.add_argument('tenant'); h.add_argument('project')
    a=sub.add_parser('verify-audit'); a.add_argument('--anchor-file'); a.add_argument('--write-anchor'); q=sub.add_parser('quarantine'); q.add_argument('job_id'); q.add_argument('--confirm',required=True)
    b=sub.add_parser('benchmark'); b.add_argument('--repeats',type=int,choices=(1,2,3),default=1)
    args=p.parse_args()
    if args.cmd=='benchmark':
        from .evaluation import benchmark
        result=benchmark(args.repeats); print(json.dumps(result,indent=2)); return int(result['passed']!=result['attempts'])
    if not args.key_file: p.error('Set PEMZI_SECURITY_KEY_FILE to a key file outside the repository')
    try:
        path=Path(args.key_file).expanduser().resolve(); base=Path(__file__).resolve().parents[1]; repo=next((x for x in (base,*base.parents) if (x/'.git').exists()),base)
        if path.is_relative_to(repo) or path.is_relative_to(Path(args.root).resolve()): raise ValueError('Key file must be outside repository and runtime database directory')
        if args.cmd=='init' and (Path(args.root)/'security.sqlite3').exists() and not path.exists(): raise ValueError('Existing database: restore original key, do not generate a replacement')
        g=Gateway(args.root,key_file(path,create=args.cmd=='init' and not path.exists()))
        if args.cmd=='init': print('Initialized; preserve key separately. No default accounts.')
        elif args.cmd=='provision':
            password=getpass.getpass('New password (14–128 characters): '); again=getpass.getpass('Confirm password: ')
            if password!=again: raise ValueError('Passwords do not match')
            g.provision(args.username,args.tenant,args.project,args.role,password); print('Account provisioned')
        elif args.cmd=='disable': g.disable(args.username); print('Account disabled and sessions revoked')
        elif args.cmd in ('halt','unhalt'): g.set_halt(args.tenant,args.project,args.cmd=='halt'); print('Scope state updated')
        elif args.cmd=='quarantine': g.quarantine(args.job_id,args.confirm); print('Quarantined; no replay')
        elif args.cmd=='verify-audit':
            anchor=json.loads(Path(args.anchor_file).read_text(encoding='utf-8')) if args.anchor_file else None
            result=g.verify_audit(anchor); print(json.dumps(result,indent=2))
            if args.write_anchor:
                with Path(args.write_anchor).open('x',encoding='utf-8') as f: json.dump(result,f)
                print('Anchor created; retain independently in trusted storage')
        return 0
    except Exception as e:
        print(f'Operation failed ({type(e).__name__}): {str(e) if type(e) in (ValueError,) else "inspect local setup or integrity; no secrets printed"}',file=sys.stderr); return 1
if __name__=='__main__': raise SystemExit(main())
