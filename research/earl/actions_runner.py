#!/usr/bin/env python3
"""Headless EARL runner. Never log private source text or publish original bytes."""
import argparse, collections, hashlib, json, os, pathlib, re, struct, sys, zipfile
from pathlib import Path

def digest(b): return hashlib.sha256(b).hexdigest()

def e32(a):
    if len(a)<124 or a[16:20]!=b'EPOC': raise ValueError('E32 signature')
    u=lambda o:struct.unpack_from('<I',a,o)[0]
    size,text,off,base=u(0x30),u(0x60),u(0x64),u(0x4c)
    if not 0<text<=size or off+size>len(a): raise ValueError('E32 bounds')
    pos=u(0x6c); p=pos+4; imports=[]
    for _ in range(u(0x54)):
        no,n=struct.unpack_from('<II',a,p)
        if n>100000 or p+8+4*n>len(a):raise ValueError('import bounds')
        start=pos+no
        if not pos<=start<len(a):raise ValueError('name bounds')
        name=a[start:a.index(b'\0',start)].decode('latin1')
        first=len(imports)
        imports.extend({'dll':name,'ordinal':u(p+8+k*4),'slot_candidate':hex(base+text+4*(first+k))} for k in range(n))
        p+=8+n*4
    # This particular E32 build stores the import ordinals in the trailing code slots.
    # Match each ordinal independently, then recover direct ARM trampoline-to-slot links.
    if text+4*len(imports)>size:raise ValueError('Import slots exceed code')
    ordinal_matches=0
    for i,rec in enumerate(imports):
        actual=u(off+text+4*i)
        rec['stored_ordinal']=actual;rec['ordinal_match']=actual==rec['ordinal']
        ordinal_matches+=int(rec['ordinal_match'])
    thunks=[]
    for i in range(0,text-15,4):
        if struct.unpack_from('<3I',a,off+i)!=(0xe59fc004,0xe59cc000,0xe12fff1c):continue
        ptr=u(off+i+12);delta=ptr-base-text
        if delta<0 or delta%4 or delta//4>=len(imports):continue
        idx=delta//4;rec=imports[idx]
        thunks.append({'address':hex(base+i),'slot_index':idx,'slot':hex(ptr),'dll':rec['dll'],'ordinal':rec['ordinal'],'ordinal_match':rec['ordinal_match']})
    trailing=[u(off+text+4*i) for i in range(len(imports),(size-text)//4)]
    return {'base':base,'code_size':size,'text_size':text,'code_offset':off,'entry_offset':u(0x44),'code_reloc_offset':u(0x70),'imports':imports,'ordinal_matches':ordinal_matches,'thunks':thunks,'unique_thunk_slots':len({r['slot_index'] for r in thunks}),'extra_trailing_words':trailing,'scope':'file slot identities, not runtime loader resolution'},a[off:off+size]

def namehash(s):
    return (0x12345678+sum((i*c)<<((i&3)*8) for i,c in enumerate(s)))&0xffffffff

def pak_index(pak):
    if len(pak)<20:raise ValueError('PAK short')
    n=struct.unpack_from('<I',pak,16)[0]
    if n>10000 or 20+16*n>len(pak):raise ValueError('PAK index bounds')
    rows=[]
    for i in range(n):
        h,o,usize,packed=(v^0xaaaaaaaa for v in struct.unpack_from('<4I',pak,20+16*i))
        typ,csize=packed>>24,packed&0xffffff
        if o<20+16*n or o+csize>len(pak) or usize>16_000_000:raise ValueError('PAK payload bounds')
        raw=bytes(x^0xaa for x in pak[o:o+csize])
        if typ==2 and (len(raw)<4 or struct.unpack_from('<I',raw)[0]!=usize):raise ValueError('LZARI size')
        if typ==3 and not raw.startswith(b'IMP\n'):raise ValueError('IMP signature')
        rows.append(dict(index=i,hash=h,offset=o,usize=usize,csize=csize,type=typ,compressed_sha256=digest(raw)))
    ordered=sorted(rows,key=lambda r:r['offset'])
    if any(x['offset']+x['csize']>y['offset'] for x,y in zip(ordered,ordered[1:])):raise ValueError('PAK overlap')
    return rows

def parse_functions(path):
    functions={}
    with zipfile.ZipFile(path) as z:
        for f in z.infolist():
            if not re.fullmatch(r'[0-9a-fA-F]{8}\.txt',f.filename):continue
            if f.file_size>2_000_000:raise ValueError('function too large')
            t=z.read(f).decode(errors='replace')
            a=re.search(r'^ENTRY ([0-9a-fA-F]{8})$',t,re.M)
            if not a:raise ValueError('missing function entry')
            key=a[1].lower()
            if key in functions:raise ValueError('duplicate function')
            c=re.search(r'^CALLEES (.*)$',t,re.M)
            calls=sorted(set(re.findall(r'[0-9a-fA-F]{8}',c[1]))) if c else []
            functions[key]={'address':key,'name':re.search(r'^NAME (.*)$',t,re.M)[1],
                'body_bytes':int(re.search(r'^BODY_BYTES (\d+)$',t,re.M)[1]),
                'calls':[v.lower() for v in calls],'data_refs':sorted(set(re.findall(r'DAT_([0-9a-f]{8})',t))),
                'offset_candidates':dict(collections.Counter(re.findall(r'(?:param_\d+|[iu]Var\d+)\s*\+\s*(0x[0-9a-f]+)',t))),
                'indirect_warning':'indirect jump' in t,'decompiler_status':re.search(r'^STATUS (.*)$',t,re.M)[1]}
    return functions

def write(path,obj):
    path.write_text(json.dumps(obj,indent=2,sort_keys=True))

def static(lab,out):
    a=(lab/'inputs/original/ExplodeArena.app').read_bytes()
    p=(lab/'inputs/original/data.pak').read_bytes()
    assert digest(a)=='0f08f8580b76cadd21cb70a5fac72f62465f263cfed29c9481911ab2ade1a6a3'
    assert digest(p)=='cd4f4d04e8a2cb6b7f3f2c09fb8a7fd7451cab803687f699cb466c1d8565b706'
    header,code=e32(a); rows=pak_index(p)
    z=lab/'arm_analysis/app-0f08f858-ghidra-11.4.3-v1/functions_checkpoint.zip'
    assert digest(z.read_bytes())=='28e157fa867d2d9f00c2bf0874838fa3c8a2f9c0dcc8ea7a8b29f3f4a5a906be'
    funcs=parse_functions(z)
    edges=[(a,b) for a,f in funcs.items() for b in f['calls']]
    rev=collections.defaultdict(list)
    for x,y in edges:rev[y].append(x)
    groups=collections.defaultdict(list)
    for a,f in funcs.items():
        for d in f['data_refs']:groups[d].append(a)
    anchors={'fixed_mul':'10004378','pak_name_hash':'1000c05c','tile_add':'1002c3dc','tile_sub':'1002ca54','pak_read_candidate':'1000bae8','pak_open_candidate':'1000bdcc','lzari_candidate':'100192d4','imp_candidate':'10013074','input_dispatch_candidate':'10014c88'}
    neighborhoods={}
    for name,addr in anchors.items():
        seen={addr:0}; queue=[addr]
        for cur in queue:
            if seen[cur]>=3:continue
            for n in sorted(set(rev[cur]+funcs.get(cur,{}).get('calls',[]))):
                if n not in seen:seen[n]=seen[cur]+1;queue.append(n)
        neighborhoods[name]={'anchor':addr,'distance':seen}
    # Build instruction reference and literal pool evidence from original text. Linear sweep
    # can include data; retain explicit distinction from confirmed Ghidra function entry.
    from capstone import Cs,CS_ARCH_ARM,CS_MODE_ARM
    from capstone.arm import ARM_OP_IMM,ARM_OP_MEM,ARM_REG_PC
    cs=Cs(CS_ARCH_ARM,CS_MODE_ARM);cs.detail=True;cs.skipdata=True
    bl=[];literal=[]
    for ins in cs.disasm(code[:header['text_size']],header['base']):
        if not ins.id:continue
        if ins.mnemonic.startswith(('bl','b.l')) and ins.operands and ins.operands[0].type==ARM_OP_IMM:
            target=ins.operands[0].imm
            if header['base']<=target<header['base']+header['text_size']:
                bl.append({'site':hex(ins.address),'target':hex(target),'known_entry':('%08x'%target) in funcs})
        if ins.mnemonic.startswith('ldr'):
            for op in ins.operands:
                if op.type==ARM_OP_MEM and op.mem.base==ARM_REG_PC:
                    adr=ins.address+8+op.mem.disp
                    i=adr-header['base']
                    if 0<=i<=len(code)-4:
                        literal.append({'site':hex(ins.address),'pool':hex(adr),'word':hex(struct.unpack_from('<I',code,i)[0])})
    write(out/'e32_imports.json',header);write(out/'pak_index.json',rows)
    write(out/'function_index.json',funcs);write(out/'call_graph.json',{'edges':edges,'unresolved':[(a,b) for a,b in edges if b not in funcs]})
    write(out/'shared_data_refs.json',dict(groups));write(out/'anchor_neighborhoods.json',neighborhoods)
    write(out/'arm_linear_candidates.json',{'bl_candidates':bl,'literal_pool_candidates':literal,'warning':'linear sweep may include data; not confirmed CFG'})
    return dict(status='PASS_STATIC_INDEX',functions=len(funcs),edges=len(edges),pak_entries=len(rows),imports=len(header['imports']),ordinal_matches=header['ordinal_matches'],unique_thunk_slots=header['unique_thunk_slots'],bl_candidates=len(bl),literal_candidates=len(literal),original_parity='NOT_ESTABLISHED')

def selftest():
    import tempfile
    import capstone,unicorn
    from unicorn.arm_const import UC_ARM_REG_R0
    with tempfile.TemporaryDirectory() as td:
        z=Path(td)/'f.zip'
        with zipfile.ZipFile(z,'w') as f:f.writestr('10000000.txt','ENTRY 10000000\nNAME synthetic\nBODY_BYTES 4\nCALLEES 10000004,\nSTATUS DECOMPILED\n')
        assert parse_functions(z)['10000000']['calls']==['10000004']
    data=b'abc';hdr=bytearray(20);struct.pack_into('<I',hdr,16,1)
    payload=bytes(x^0xaa for x in data)
    idx=struct.pack('<4I',*(x^0xaaaaaaaa for x in (namehash(b'test'),36,3,3)))
    assert pak_index(bytes(hdr)+idx+payload)[0]['usize']==3
    try:pak_index(bytes(hdr)+idx+payload[:-1])
    except ValueError:pass
    else:raise AssertionError('truncated PAK accepted')
    # mov r0,#42; bx lr -- synthetic ARM, independent of game.
    c=bytes.fromhex('2a00a0e31eff2fe1')
    m=unicorn.Uc(unicorn.UC_ARCH_ARM,unicorn.UC_MODE_ARM);m.mem_map(0x1000,0x1000);m.mem_write(0x1000,c)
    m.reg_write(unicorn.arm_const.UC_ARM_REG_LR,0x1100);m.emu_start(0x1000,0x1100,count=10)
    assert m.reg_read(UC_ARM_REG_R0)==42
    assert len(list(capstone.Cs(capstone.CS_ARCH_ARM,capstone.CS_MODE_ARM).disasm(c,0x1000)))==2
    print('PASS synthetic ARM execution, disassembly, archive bounds and function parser')

def run_previous(lab,notebook):
    # Reuse reviewed RE-17 stages, without Colab, GUI, Drive mounting or re-decompilation.
    nb=json.loads(notebook.read_text());cells=[''.join(c['source']) for c in nb['cells'] if c['cell_type']=='code']
    first=cells[0];start=first.index('OUT=LAB/')
    prefix='from pathlib import Path\nimport os, json, hashlib, struct, zipfile, re, collections, random, sys, subprocess, time, traceback, itertools\nfrom datetime import datetime, timezone\nLAB=Path('+repr(str(lab))+')\n'
    sources=[prefix+first[start:]]+cells[1:]
    compiled=[compile(s,'EARL-RE17-cell-%d'%i,'exec') for i,s in enumerate(sources)]
    scope={'__name__':'__main__'}
    for c in compiled:exec(c,scope)
    return scope['status']

def main():
    ap=argparse.ArgumentParser();ap.add_argument('mode',choices=['selftest','static','arm']);ap.add_argument('--lab',type=Path);ap.add_argument('--out',type=Path);args=ap.parse_args()
    if args.mode=='selftest':selftest();return
    if not args.lab or not args.out:ap.error('lab/out required')
    args.out.mkdir(parents=True,exist_ok=True)
    if args.mode=='static':res=static(args.lab,args.out)
    else:res=run_previous(args.lab,Path(__file__).with_name('00_MASTER_CONTROLLER.ipynb'))
    write(args.out/(args.mode+'_status.json'),res)
    if args.mode=='arm' and any(x.get('status')=='ERROR' for x in res.get('tracks',{}).values()):sys.exit(2)
if __name__=='__main__':main()
