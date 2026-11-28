"""PostgreSQL custom-format backup and restore wrappers."""
import argparse, os, subprocess
from pathlib import Path
def backup(url,output):
    if not url: raise ValueError("GSS_DATABASE_URL is required")
    target=Path(output); target.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run(["pg_dump","--format=custom","--no-owner","--file",str(target),url],check=True)
    if not target.is_file() or target.stat().st_size==0: raise RuntimeError("Backup output is empty")
    return target
def restore(url,source,clean=False):
    if not url: raise ValueError("GSS_DATABASE_URL is required")
    path=Path(source)
    if not path.is_file() or path.stat().st_size==0: raise ValueError("Backup file missing or empty")
    args=["pg_restore","--exit-on-error","--no-owner","--dbname",url]
    if clean: args += ["--clean","--if-exists"]
    args.append(str(path)); subprocess.run(args,check=True)
def main():
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest="command",required=True)
    b=sub.add_parser("backup"); b.add_argument("output")
    r=sub.add_parser("restore"); r.add_argument("input"); r.add_argument("--clean",action="store_true")
    a=p.parse_args(); url=os.getenv("GSS_DATABASE_URL")
    if a.command=="backup": backup(url,a.output)
    else: restore(url,a.input,a.clean)
if __name__=="__main__": main()
