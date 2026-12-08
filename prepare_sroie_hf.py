"""Convert the jsdnrs/ICDAR2019-SROIE Hugging Face dataset to VeriKYC's expected layout."""
from pathlib import Path
import json
from datasets import load_from_disk

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'datasets' / 'sroie_huggingface'
DEST = ROOT / 'datasets' / 'sroie' / 'train'
IMG = DEST / 'img'
BOX = DEST / 'box'
ENT = DEST / 'entities'
for folder in (IMG, BOX, ENT):
    folder.mkdir(parents=True, exist_ok=True)

dataset = load_from_disk(str(SOURCE))
count = 0
for index, row in enumerate(dataset):
    stem = f'hf_sroie_{index + 1:04d}'
    image = row['image']
    if image is None:
        continue
    image.convert('RGB').save(IMG / f'{stem}.jpg', quality=95)

    words = row.get('words') or []
    boxes = row.get('bboxes') or []
    lines = []
    for word, bbox in zip(words, boxes):
        if not isinstance(bbox, (list, tuple)) or len(bbox) < 4:
            continue
        x1, y1, x2, y2 = [int(round(float(v))) for v in bbox[:4]]
        # SROIE's original box-file convention: coordinates followed by quoted text.
        safe_word = str(word).replace('"', "'").replace('\n', ' ').strip()
        lines.append(f'{x1},{y1},{x2},{y2},"{safe_word}"')
    (BOX / f'{stem}.txt').write_text('\n'.join(lines), encoding='utf-8')

    entities = row.get('entities') or {}
    (ENT / f'{stem}.txt').write_text(
        json.dumps(entities, ensure_ascii=False, indent=2), encoding='utf-8'
    )
    count += 1

print(f'Converted {count} SROIE records.')
print(f'Images:   {IMG}')
print(f'Boxes:    {BOX}')
print(f'Entities: {ENT}')
print('Next run: py .\\scripts_prepare_benchmarks.py')
