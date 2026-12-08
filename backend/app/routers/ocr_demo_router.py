from pathlib import Path
from tempfile import NamedTemporaryFile
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse
from ..services.ocr_service import run_ocr_on_image, get_ocr_capabilities
from ..services.extractor import extract_fields_from_pages
from ..services.masking import mask_field_value, redact_sensitive_text_for_log

router=APIRouter(tags=['OCR Live Demo'])

@router.get('/demo', include_in_schema=False)
def demo_page():
    return FileResponse(Path(__file__).resolve().parents[1]/'static'/'demo.html')

@router.get('/api/ocr-demo/capabilities')
def capabilities(): return get_ocr_capabilities()

@router.post('/api/ocr-demo/process')
async def process_demo(file: UploadFile=File(...), document_type: str=Form('KYC Application Form'), language: str=Form('eng')):
    suffix=Path(file.filename or 'upload.png').suffix.lower()
    if suffix not in {'.png','.jpg','.jpeg','.tif','.tiff'}: raise HTTPException(400,'Upload a PNG or JPEG image for this live demo.')
    data=await file.read()
    if len(data)>10*1024*1024: raise HTTPException(413,'Maximum demo image size is 10 MB.')
    tmp=None
    try:
        with NamedTemporaryFile(suffix=suffix,delete=False) as f: f.write(data); tmp=Path(f.name)
        page=run_ocr_on_image(tmp,lang=language)
        extracted=extract_fields_from_pages(document_type,[page])
        fields={k:{'value':mask_field_value(k, v.value, mask_sensitive=True),'confidence':v.confidence,'page':v.page_number,
                   'bbox':{'x':v.bbox_x,'y':v.bbox_y,'width':v.bbox_w,'height':v.bbox_h} if v.bbox_x is not None else None}
                for k,v in extracted.items()}
        low=[k for k,v in fields.items() if v['value'] and (v['confidence'] is None or v['confidence']<75)]
        missing=[k for k,v in fields.items() if not v['value']]
        return {'filename':file.filename,'document_type':document_type,'language_requested':language,
                'language_effective':page.engine,'ocr_text':redact_sensitive_text_for_log(page.text),'mean_confidence':page.mean_confidence,
                'image_size':{'width':page.width,'height':page.height},'fields':fields,
                'review_queue':{'low_confidence_fields':low,'missing_fields':missing},
                'status':'NEEDS REVIEW' if low or missing else 'READY FOR VALIDATION'}
    except Exception as exc: raise HTTPException(422,f'OCR processing failed: {exc}')
    finally:
        if tmp: tmp.unlink(missing_ok=True)
