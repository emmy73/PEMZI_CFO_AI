"""Trusted local operator CLI; application users cannot invoke these commands."""
import argparse,getpass,json,os,sys
from pathlib import Path
from pemzi_security.core import key_file,ROLES
from .core import Commercial
from . import ROOT

def paths(args):
    root=Path(args.root).expanduser().resolve(); key=Path(args.key_file).expanduser().resolve()
    repo=next((p for p in (ROOT,*ROOT.parents) if (p/'.git').exists()),ROOT)
    if key.is_relative_to(repo) or key.is_relative_to(root):raise ValueError('Key must be outside repository and runtime directory')
    if args.cmd=='init' and (root/'security.sqlite3').exists() and not key.exists():raise ValueError('Restore original key; never generate a replacement for an existing database')
    return root,key

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default=os.environ.get('PEMZI_COMMERCIAL_ROOT',str(ROOT/'outputs'/'commercial')));p.add_argument('--key-file',default=os.environ.get('PEMZI_COMMERCIAL_KEY_FILE'));sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('init');sub.add_parser('serve');u=sub.add_parser('provision');u.add_argument('username');u.add_argument('tenant');u.add_argument('project');u.add_argument('role',choices=ROLES)
    d=sub.add_parser('disable');d.add_argument('username')
    for name in ('halt','unhalt'):
        h=sub.add_parser(name);h.add_argument('tenant');h.add_argument('project')
    a=sub.add_parser('verify-audit');a.add_argument('--anchor-file');a.add_argument('--write-anchor');q=sub.add_parser('quarantine');q.add_argument('job_id');q.add_argument('--confirm',required=True)
    sub.add_parser('qa');args=p.parse_args()
    if args.cmd=='qa':
        from .evaluation import run_qa
        r=run_qa();print(json.dumps(r,indent=2));return int(not r['passed'])
    if not args.key_file:p.error('Set PEMZI_COMMERCIAL_KEY_FILE outside the repository')
    try:
        root,key=paths(args);g=Commercial(root,key_file(key,create=args.cmd=='init' and not key.exists()))
        if args.cmd=='init':print('Initialized isolated commercial pilot store; no default accounts. Preserve key separately.')
        elif args.cmd=='serve':
            import uvicorn
            from .web import create_app
            uvicorn.run(create_app(g),host='127.0.0.1',port=8509,workers=1,proxy_headers=False,access_log=False)
        elif args.cmd=='provision':
            pw=getpass.getpass('New unique password (14–128 characters): ')
            if pw!=getpass.getpass('Confirm password: '):raise ValueError('Passwords differ')
            g.provision(args.username,args.tenant,args.project,args.role,pw);print('Account provisioned')
        elif args.cmd=='disable':g.disable(args.username);print('Account disabled; sessions revoked')
        elif args.cmd in ('halt','unhalt'):g.set_halt(args.tenant,args.project,args.cmd=='halt');print('Scope state updated')
        elif args.cmd=='quarantine':g.quarantine(args.job_id,args.confirm);print('Quarantined; no replay')
        elif args.cmd=='verify-audit':
            anchor=json.loads(Path(args.anchor_file).read_text()) if args.anchor_file else None;r=g.verify_audit(anchor);print(json.dumps(r,indent=2))
            if args.write_anchor:
                target=Path(args.write_anchor).resolve()
                if target.is_relative_to(root) or target.is_relative_to(ROOT):raise ValueError('Anchor must be retained outside runtime and project')
                with target.open('x',encoding='utf-8') as f:json.dump(r,f)
                print('Retain anchor independently of operational database and key')
        return 0
    except Exception as e:
        print(f'Operation failed ({type(e).__name__}); verify configuration or integrity. No secrets printed.',file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
