"""Build VeriKYC's normalized manifest from locally downloaded FUNSD/SROIE data.

Expected official layouts:
  datasets/funsd/{training_data,testing_data}/*.json and corresponding PNGs
  datasets/sroie/{train,test}/{img,box,entities}/...
No dataset is downloaded by this script.
"""
from __future__ import annotations
import argparse, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'datasets' / 'manifest.jsonl'

def norm(s):
    return re.sub(r'\s+', ' ', str(s or '')).strip()

def field_map(obj):
    out = {}
    aliases = {
        'name':'full_name', 'company':'merchant_name', 'merchant_name':'merchant_name',
        'date':'document_date', 'document_date':'document_date',
        'address':'address', 'total':'total', 'id':'id_number',
        'dob':'date_of_birth', 'date_of_birth':'date_of_birth',
        'full_name':'full_name', 'document_date':'document_date'
    }
    for k,v in (obj or {}).items():
        key = aliases.get(str(k).strip().lower())
        if key and norm(v): out[key] = norm(v)
    return out

def funsd_records(base: Path):
    if not base.exists(): return []
    records=[]
    json_files = list(base.rglob('*.json'))
    for jf in json_files:
        try: data=json.loads(jf.read_text(encoding='utf-8'))
        except Exception: continue
        # FUNSD annotation JSON has a top-level "form" list and image usually shares basename.
        image=None
        for ext in ('.png','.jpg','.jpeg'):
            candidate=jf.with_suffix(ext)
            if candidate.exists(): image=candidate; break
        if image is None:
            candidates=list(base.rglob(jf.stem+'.png'))
            if candidates: image=candidates[0]
        if image is None: continue
        form=data.get('form',[]) if isinstance(data,dict) else []
        lines=[]; fields={}
        for item in form:
            words=item.get('words',[]) or []
            value=norm(' '.join(w.get('text','') for w in words) or item.get('text',''))
            if value: lines.append(value)
            label=norm(item.get('label','')).lower().replace(' ','_')
            if label in {'question','header','other'}: continue
            key={'answer':None,'header':None}.get(label)
            # Preserve labelled key-value answers; benchmark field extraction is only
            # enabled for labels that map cleanly to VeriKYC's schema.
            mapped=field_map({label:value})
            fields.update(mapped)
        records.append({'image':image.relative_to(ROOT).as_posix(),'dataset':'FUNSD',
                        'document_type':'KYC Application Form','language':'eng',
                        'text':' '.join(lines),'fields':fields})
    return records

def sroie_records(base: Path):
    if not base.exists(): return []
    records=[]
    for split in ('train','test','training','testing'):
        split_dir=base/split
        if not split_dir.exists(): continue
        img_dir=split_dir/'img'; box_dir=split_dir/'box'; ent_dir=split_dir/'entities'
        if not img_dir.exists(): continue
        for image in sorted(p for p in img_dir.iterdir() if p.suffix.lower() in {'.jpg','.jpeg','.png'}):
            stem=image.stem
            box=box_dir/(stem+'.txt')
            ent=ent_dir/(stem+'.txt')
            lines=[]
            if box.exists():
                for line in box.read_text(encoding='utf-8-sig',errors='replace').splitlines():
                    parts=line.split(',',8)
                    if len(parts)>=9: lines.append(norm(parts[8].strip().strip('"')))
            entities={}
            if ent.exists():
                raw=ent.read_text(encoding='utf-8-sig',errors='replace').strip()
                try: entities=json.loads(raw)
                except Exception: pass
            fields=field_map(entities)
            records.append({'image':image.relative_to(ROOT).as_posix(),'dataset':'SROIE',
                            'document_type':'Receipt','language':'eng',
                            'text':' '.join(x for x in lines if x),'fields':fields})
    return records

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',default=str(OUT))
    args=parser.parse_args()
    records=[]
    records += funsd_records(ROOT/'datasets'/'funsd')
    records += sroie_records(ROOT/'datasets'/'sroie')
    # Preserve existing synthetic labelled records.
    synthetic=ROOT/'datasets'/'synthetic_manifest.jsonl'
    if synthetic.exists():
        for line in synthetic.read_text(encoding='utf-8').splitlines():
            if line.strip(): records.append(json.loads(line))
    out=Path(args.output); out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in records),encoding='utf-8')
    print(f'Wrote {len(records)} records to {out}')
    for name in ('FUNSD','SROIE','synthetic_ids'):
        print(f'  {name}: {sum(r.get("dataset")==name for r in records)}')
    if not any(r.get('dataset') in {'FUNSD','SROIE'} for r in records):
        print('No FUNSD/SROIE samples found. Place the official files in datasets/funsd and datasets/sroie first.')

if __name__=='__main__': main()
