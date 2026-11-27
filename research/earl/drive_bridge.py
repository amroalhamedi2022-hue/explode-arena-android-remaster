#!/usr/bin/env python3
"""Private Drive transport for trusted GitHub push/workflow_dispatch; no public artifacts."""
import argparse, hashlib, json, os, shutil, sys, zipfile
from pathlib import Path
import requests
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request, AuthorizedSession
BASE='https://www.googleapis.com/drive/v3'
INPUTS={
 'app':('inputs/original/ExplodeArena.app','0f08f8580b76cadd21cb70a5fac72f62465f263cfed29c9481911ab2ade1a6a3',355988),
 'pak':('inputs/original/data.pak','cd4f4d04e8a2cb6b7f3f2c09fb8a7fd7451cab803687f699cb466c1d8565b706',409088),
 'functions':('arm_analysis/app-0f08f858-ghidra-11.4.3-v1/functions_checkpoint.zip','28e157fa867d2d9f00c2bf0874838fa3c8a2f9c0dcc8ea7a8b29f3f4a5a906be',598040),
 'reference':('reference_analysis/e6b9dccc6e0ef61b7f5d165d7e7d85bd006776a9.bin','b091db59bac8a0d05c00c004c0abbc91d8a7b5312a5b0227993c2116151d040f',329820)}
def connect():
    cfg=json.loads(os.environ['EARL_DRIVE_CONFIG'])
    creds=Credentials(None,refresh_token=cfg['refresh_token'],token_uri='https://oauth2.googleapis.com/token',client_id=cfg['client_id'],client_secret=cfg['client_secret'])
    creds.refresh(Request());return cfg,AuthorizedSession(creds)
def fetch(lab,cfg,s):
    for name,(rel,h,size) in INPUTS.items():
        r=s.get(BASE+'/files/'+cfg['files'][name],params={'alt':'media'},stream=True,timeout=60);r.raise_for_status()
        path=lab/rel;path.parent.mkdir(parents=True,exist_ok=True)
        total=0;digest=hashlib.sha256()
        with path.open('wb') as f:
            for block in r.iter_content(65536):
                total+=len(block)
                if total>size:raise ValueError('input size mismatch')
                digest.update(block);f.write(block)
        if total!=size or digest.hexdigest()!=h:raise ValueError('input identity mismatch')
    (lab/'latest_arm_run.json').write_text(json.dumps({'path':'arm_analysis/app-0f08f858-ghidra-11.4.3-v1','original_app_sha256':INPUTS['app'][1]}))
def upload(lab,cfg,s):
    # Confirm output folder is not public or domain-visible; inherited sharing is included.
    folder=cfg['output_folder_id'];r=s.get(BASE+'/files/'+folder,params={'fields':'id,mimeType,trashed,capabilities(canAddChildren),permissions(type,role)','supportsAllDrives':'true'},timeout=30);r.raise_for_status();meta=r.json()
    if meta.get('mimeType')!='application/vnd.google-apps.folder' or meta.get('trashed') or not meta.get('capabilities',{}).get('canAddChildren'):raise ValueError('output folder is not writable')
    if 'permissions' not in meta or any(p['type'] in ('anyone','domain') for p in meta['permissions']):raise ValueError('output folder permissions not private')
    name='earl-actions-'+os.environ.get('GITHUB_RUN_ID','local')+'-'+os.environ.get('GITHUB_RUN_ATTEMPT','1')+'-'+os.environ.get('EARL_TRACK','report')+'.zip'
    dest=lab.parent/name
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
        for base in (lab/'results',lab/'reverse_engineering'):
            if not base.is_dir():continue
            for p in base.rglob('*'):
                if p.is_file() and not p.is_symlink():z.write(p,p.relative_to(lab))
    if dest.stat().st_size>40_000_000:raise ValueError('result archive limit')
    metadata={'name':name,'parents':[folder],'mimeType':'application/zip'}
    # Drive multipart upload requires multipart/related, not requests' default multipart/form-data.
    import secrets
    boundary='earl_'+secrets.token_hex(24)
    marker=('--'+boundary).encode()
    body=(marker+b'\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n'+json.dumps(metadata).encode()+
          b'\r\n'+marker+b'\r\nContent-Type: application/zip\r\n\r\n'+dest.read_bytes()+b'\r\n'+marker+b'--\r\n')
    r=s.post('https://www.googleapis.com/upload/drive/v3/files',params={'uploadType':'multipart','fields':'id'},headers={'Content-Type':'multipart/related; boundary='+boundary},data=body,timeout=180)
    r.raise_for_status()
    # Verify provider acknowledged file creation; never print the private file ID.
    if not r.json().get('id'):raise ValueError('upload acknowledgement missing')
def main():
    a=argparse.ArgumentParser();a.add_argument('mode',choices=['fetch','upload']);a.add_argument('lab',type=Path);args=a.parse_args()
    try:
        cfg,s=connect()
        if args.mode=='fetch':fetch(args.lab,cfg,s)
        else:upload(args.lab,cfg,s)
        print('PASS private Drive '+args.mode)
    except Exception as e:
        # No URLs, tokens, response body, file IDs or paths in public logs.
        print('BLOCKED private Drive '+args.mode+' ('+type(e).__name__+')',file=sys.stderr);sys.exit(1)
if __name__=='__main__':main()
