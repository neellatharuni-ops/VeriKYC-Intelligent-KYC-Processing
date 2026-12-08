"""Generate clearly fictional identity-card-like OCR test images. No real IDs/data."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import json
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'datasets'/'synthetic_ids'; OUT.mkdir(parents=True,exist_ok=True)
try: font=ImageFont.truetype('DejaVuSans.ttf',25); small=ImageFont.truetype('DejaVuSans.ttf',17)
except OSError: font=small=ImageFont.load_default()
records=[]
for i,(name,code,dob,address) in enumerate([
 ('Asha Demo','DEMO-0001','01/01/1990','Demo Nagar, Sample City'),
 ('Ravi Sample','DEMO-0002','12/05/1988','Test Colony, Sample City'),
 ('Meera Example','DEMO-0003','23/09/1995','Fictional Street, Sample City')],1):
    im=Image.new('RGB',(1100,620),'#f5f7fb'); d=ImageDraw.Draw(im)
    d.rounded_rectangle((25,25,1075,595),radius=28,fill='#ffffff',outline='#1d3557',width=5)
    d.rounded_rectangle((25,25,1075,125),radius=25,fill='#17365d')
    d.text((65,52),'SYNTHETIC TEST ID  ·  NOT A REAL IDENTITY DOCUMENT',font=font,fill='white')
    d.text((65,165),'SAMPLE IDENTITY CARD',font=font,fill='#17365d')
    for j,(label,value) in enumerate([('Name',name),('ID Number',code),('Date of Birth',dob),('Address',address)]):
        y=235+j*78; d.text((70,y),label+':',font=small,fill='#52657f'); d.text((300,y),value,font=font,fill='#111827')
    d.text((65,535),'FOR OCR BENCHMARKING ONLY  ·  ALL DETAILS ARE FICTIONAL',font=small,fill='#b42318')
    p=OUT/f'synthetic_id_{i:03}.png'; im.save(p)
    text=f'SYNTHETIC TEST ID NOT A REAL IDENTITY DOCUMENT SAMPLE IDENTITY CARD Name: {name} ID Number: {code} Date of Birth: {dob} Address: {address}'
    records.append({'image':str(p.relative_to(ROOT)),'dataset':'synthetic_ids','document_type':'Identity Card','language':'eng','text':text,
                    'fields':{'full_name':name,'id_number':code,'date_of_birth':dob,'address':address}})
with (ROOT/'datasets'/'synthetic_manifest.jsonl').open('w',encoding='utf-8') as f:
    for row in records: f.write(json.dumps(row,ensure_ascii=False)+'\n')
print(f'Generated {len(records)} fictional ID-card images in {OUT}')
