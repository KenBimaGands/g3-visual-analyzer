"""Safe dashboard input and presentation helpers; all scoring stays in g3_pipeline."""
import csv
import io
import json
import re
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from g3_pipeline.new_dataset import ExcelPipeline, InputError, export_analysis

MAX_FILES = 2000
MAX_BYTES = 250 * 1024 * 1024
IMAGE_SUFFIXES = {'.png','.jpg','.jpeg','.webp','.bmp','.tif','.tiff'}


# Create an isolated session directory that cannot overwrite existing datasets.
def session_directory():
    return Path(tempfile.mkdtemp(prefix='g3_dashboard_'))


# Copy an upload to an exclusive destination inside the isolated working directory.
def save_upload(root, name, content):
    name = str(name).replace('\\','/')
    parts = PurePosixPath(name)
    if not name or name.startswith('/') or re.match(r'^[A-Za-z]:',name) or any(x in ('.','..') for x in name.split('/')):
        raise InputError('INVALID_UPLOAD_PATH', f'Unsafe upload path: {name}')
    target = (Path(root)/parts).resolve()
    if not target.is_relative_to(Path(root).resolve()): raise InputError('INVALID_UPLOAD_PATH', f'Unsafe upload path: {name}')
    target.parent.mkdir(parents=True,exist_ok=True)
    try:
        with target.open('xb') as f: f.write(content)
    except FileExistsError as e: raise InputError('DUPLICATE_UPLOAD', f'Duplicate upload path: {name}') from e
    return target


# Extract only ordinary files, after checking paths, symlinks, counts, and expanded size.
def extract_zip(root, content):
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            entries = z.infolist()
            if len(entries)>MAX_FILES or sum(x.file_size for x in entries)>MAX_BYTES: raise InputError('UPLOAD_TOO_LARGE','ZIP has too many files or exceeds 250 MB when extracted.')
            for entry in entries:
                name=entry.filename.replace('\\','/')
                if name.startswith('__MACOSX/') or name.endswith('/.DS_Store'): continue
                if stat.S_ISLNK(entry.external_attr >> 16): raise InputError('INVALID_UPLOAD_PATH',f'Symbolic links are not allowed: {name}')
                if entry.is_dir():
                    if name.startswith('/') or re.match(r'^[A-Za-z]:',name) or any(x in ('.','..') for x in name.rstrip('/').split('/')): raise InputError('INVALID_UPLOAD_PATH',f'Unsafe ZIP path: {name}')
                    continue
                if Path(name).suffix.lower() not in IMAGE_SUFFIXES|{'.xlsx'}: raise InputError('INVALID_UPLOAD_FILE',f'Unsupported ZIP file: {name}')
                save_upload(root,name,z.read(entry))
    except (zipfile.BadZipFile, RuntimeError, OSError) as e:
        raise InputError('INVALID_ZIP',f'Cannot read ZIP: {e}') from e


# Validate an uploaded workbook/images or ZIP using the existing Stage 2 adapter.
def uploaded_dataset(root, app, workbook=None, images=(), archive=None):
    root=Path(root)
    if archive is not None:
        extract_zip(root,archive)
        workbooks=[p for p in root.rglob('*') if p.is_file() and p.suffix.lower()=='.xlsx']
        if len(workbooks)!=1: raise InputError('WORKBOOK_COUNT',f'ZIP must contain exactly one .xlsx workbook; found {len(workbooks)}.')
        path=workbooks[0]; dataset=path.parent
    else:
        if workbook is None: raise InputError('MISSING_WORKBOOK','Choose an Excel workbook.')
        if not images: raise InputError('MISSING_SCREENSHOT','Choose at least one screenshot.')
        if len(images)>MAX_FILES or sum(len(data) for _,data in images)+len(workbook[1])>MAX_BYTES: raise InputError('UPLOAD_TOO_LARGE','Uploads exceed the 250 MB or file-count limit.')
        if Path(workbook[0]).suffix.lower()!='.xlsx': raise InputError('INVALID_WORKBOOK','Choose an .xlsx workbook.')
        path=save_upload(root,workbook[0],workbook[1]); dataset=root
        for name,data in images:
            if Path(name).suffix.lower() not in IMAGE_SUFFIXES: raise InputError('INVALID_UPLOAD_FILE',f'Unsupported image: {name}')
            save_upload(root/'screenshots',name,data)
    return ExcelPipeline(dataset,path,app)


# Return a stable, descriptive context label without classifying consistency.
def context_label(pair):
    n=pair['context']['navigation']['available']; r=pair['context']['role']['available']
    return 'Both' if n and r else 'Navigation only' if n else 'Role only' if r else 'Traditional fallback'


# Describe the original source-specific weights using the actual availability flags.
def weight_explanation(pair):
    n=pair['context']['navigation']['available']; r=pair['context']['role']['available']
    terms=[f"{100-30*int(n)-20*int(r)}% Traditional"]
    if n: terms.append('30% Navigation')
    if r: terms.append('20% Role')
    return ' + '.join(terms) + ('; unavailable context weight returns to Traditional.' if not (n and r) else '.')


# This review threshold is illustrative and does not change the research scores.
LOW_SCORE = 0.5


def low_score(value):
    return value is not None and value < LOW_SCORE


# Flatten backend pairs for tables and CSV without rounding numerical values.
def pair_rows(pairs, screens):
    rows=[]
    for r in pairs:
        a=r['screen_a']; b=r['screen_b']; n=r['context']['navigation']; role=r['context']['role']
        row=dict(flow=screens[a].get('flow_id',''),screen_a=a,screen_b=b,role_a=screens[a]['role_l1'],role_b=screens[b]['role_l1'],color=r['traditional']['color'],density=r['traditional']['density'],layout=r['traditional']['layout'],traditional=r['traditional']['composite'],navigation=n['score'],role=role['score'],weighted_g3=r['weighted_g3'],difference=r['delta_g3_minus_traditional'],context=context_label(r))
        for name,label in [('color','color'),('density','density'),('layout','layout'),('traditional','traditional'),('navigation','navigation'),('role','role'),('weighted_g3','G3')]:
            row['g3_warning' if name=='weighted_g3' else name+'_warning']='⚠ Low '+label if low_score(row[name]) else ''
        row['low_scores']=', '.join(row[key].replace('⚠ Low ','') for key in ('color_warning','density_warning','layout_warning','traditional_warning','navigation_warning','role_warning','g3_warning') if row[key]) or 'None'
        rows.append(row)
    return sorted(rows,key=lambda x:(x['weighted_g3'],x['screen_a'],x['screen_b']))


# Highlight a pair's identity and each low score without changing the data.
def review_row_style(row):
    fields={'color_warning':'color','density_warning':'density','layout_warning':'layout','traditional_warning':'traditional','navigation_warning':'navigation','role_warning':'role','g3_warning':'weighted_g3'}
    flagged={key for key in fields if row[key]}
    highlighted=set(flagged) | {fields[key] for key in flagged}
    if flagged: highlighted.update(('flow','screen_a','screen_b','low_scores'))
    return ['color: #a50f15; background-color: #ffebee' if name in highlighted else '' for name in row.index]


# Export the backend's own full-precision reports in an isolated temporary folder.
def run_analysis(pipeline, flow, scope):
    result=pipeline.flow(pipeline.app,flow,scope)
    temp=Path(tempfile.mkdtemp(prefix='g3_report_'))
    try:
        out=export_analysis(pipeline,result,temp/'report')
        files={p.name:p.read_bytes() for p in out.iterdir() if p.is_file()}
        # Keep all source evidence and availability flags from the backend; do not recompute scores.
        evidence=[{'screen_a':r['screen_a'],'screen_b':r['screen_b'],'context':r['context']} for r in result['pairs']]
        files['context_evidence.json']=json.dumps({'provenance':result['provenance'],'pairs':evidence},indent=2,ensure_ascii=False,allow_nan=False).encode()
        # Add review flags while preserving the backend's full-precision CSV values.
        reader=csv.DictReader(io.StringIO(files['flow_analysis.csv'].decode('utf-8')))
        output=io.StringIO(newline='')
        warning_fields=['color_warning','density_warning','layout_warning','traditional_warning','navigation_warning','role_warning','g3_warning']
        writer=csv.DictWriter(output,fieldnames=reader.fieldnames+warning_fields)
        writer.writeheader()
        for row in reader:
            for name,label in [('color','color'),('density','density'),('layout','layout'),('traditional','traditional'),('navigation','navigation'),('role','role'),('weighted_g3','G3')]:
                row['g3_warning' if name=='weighted_g3' else name+'_warning']='Low '+label if row[name] and low_score(float(row[name])) else ''
            writer.writerow(row)
        files['review_queue.csv']=output.getvalue().encode('utf-8')
        return result,files
    finally:
        shutil.rmtree(temp)
