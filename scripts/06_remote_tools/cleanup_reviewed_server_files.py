"""Delete only reviewed cache/temp paths on the Linux build host; requires --apply."""
import argparse, json, os, pathlib, shutil, subprocess, time
parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
if os.geteuid()!=0: raise SystemExit('Run as root to inspect mounts and open files')
def used():
 return {p:dict(zip(('total','used','free'),shutil.disk_usage(p))) for p in ('/','/data/disk_sea')}
def mounted_under(p):
 for line in pathlib.Path('/proc/self/mountinfo').read_text().splitlines():
  m=line.split()[4].replace('\\040',' ')
  if m==str(p) or m.startswith(str(p)+'/'):return True
 return False
opened=[]
for entry in pathlib.Path('/proc').iterdir():
 if not entry.name.isdigit():continue
 try:
  for fd in (entry/'fd').iterdir():
   try:opened.append(os.readlink(fd).removesuffix(' (deleted)'))
   except OSError:pass
 except OSError:pass
report={'before':used(),'removed':[],'skipped':[],'maintenance':[],'apply':args.apply}
def remove(p):
 p=pathlib.Path(p)
 if not p.exists() and not p.is_symlink():return
 # Explicit roots only; never follow a symlink to another target.
 if not any(str(p).startswith(x) for x in ('/home/yan/.local/share/Trash/','/home/yan/.trae-cn-server/manager-logs/','/home/yan/.config/Qoder/SharedClientCache','/home/yan/.cache/pip/','/tmp/','/data/disk_sea/logcode/honghe_rk3588/project/')):raise RuntimeError(str(p))
 if p.parent.resolve()!=p.parent or mounted_under(p) or any(x==str(p) or x.startswith(str(p)+'/') for x in opened):
  report['skipped'].append({'path':str(p),'reason':'symlink parent, mounted subtree, or open file'});return
 if args.apply:
  if p.is_symlink() or p.is_file():p.unlink()
  else:shutil.rmtree(p)
 report['removed'].append(str(p));print('REMOVED' if args.apply else 'CANDIDATE',p,flush=True)
for parent in ('/home/yan/.local/share/Trash/files','/home/yan/.local/share/Trash/info','/home/yan/.local/share/Trash/expunged','/home/yan/.cache/pip'):
 p=pathlib.Path(parent)
 if p.is_dir() and not p.is_symlink():
  for child in p.iterdir():remove(child)
parent=pathlib.Path('/home/yan/.trae-cn-server/manager-logs')
if parent.is_dir():
 for child in parent.iterdir():
  latest=max((x.stat().st_mtime for x in child.rglob('*') if x.is_file()),default=child.stat().st_mtime)
  if latest<time.time()-30*86400:remove(child)
remove('/home/yan/.config/Qoder/SharedClientCache')
loops=json.loads(subprocess.check_output(['losetup','--json','--list','--output','BACK-FILE']))
backs={x.get('back-file') for x in loops.get('loopdevices',[])}
for name in ('ubuntu_22.04_honghe_rk3588.img','ubuntu_honghe_rk3588.img','ubuntu_boot.img','zf9000_boot.img'):
 p='/tmp/'+name
 if p in backs:report['skipped'].append({'path':p,'reason':'loop backing file'})
 else:remove(p)
for cache in ('/data/disk_sea/logcode/honghe_rk3588/project/runs/download-cache','/data/disk_sea/logcode/honghe_rk3588/project/fnnas-experimental/runs/download-cache'):
 p=pathlib.Path(cache)
 if p.is_dir() and not p.is_symlink():
  for child in p.iterdir():
   if child.is_file() and child.name.endswith('.gz'):remove(child)
if args.apply:
 for cmd in (['journalctl','--vacuum-size=512M'],['docker','builder','prune','--force','--filter','until=168h']):
  r=subprocess.run(cmd,capture_output=True,text=True);report['maintenance'].append({'command':cmd,'status':r.returncode,'output':r.stdout+r.stderr})
report['after']=used();print('CLEANUP_JSON='+json.dumps(report),flush=True)
