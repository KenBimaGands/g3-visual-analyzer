"""Validate Excel datasets and reuse the original fresh Traditional/G3 computation."""
import csv
import sys
from dataclasses import asdict
from importlib.metadata import PackageNotFoundError, version
import itertools
import json
import re
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook
from PIL import Image, UnidentifiedImageError
from .pipeline import Pipeline, digest, key, role


class InputError(ValueError):
    # Validate the workbook and images and build the verified scorer’s in-memory structures.
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def dependency_versions():
    names=['numpy','scipy','scikit-learn','scikit-image','Pillow','openpyxl','threadpoolctl','matplotlib']
    dependencies={name:version(name) for name in names}
    try:
        dependencies['opencv-python']=version('opencv-python')
    except PackageNotFoundError:
        dependencies['opencv-python-headless']=version('opencv-python-headless')
    return dependencies


# Read a standard sheet and validate its required, unique headers.
def sheet_rows(sheet, required):
    rows = sheet.iter_rows(values_only=True)
    header = next(rows, ())
    names = [str(x).strip().casefold() if x is not None else '' for x in header]
    missing = required - set(names)
    if missing:
        raise InputError('INVALID_COLUMNS', f'{sheet.title}: missing columns {sorted(missing)}')
    if len([n for n in names if n]) != len(set(n for n in names if n)):
        raise InputError('INVALID_COLUMNS', f'{sheet.title}: duplicate column names')
    result = []
    for number, row in enumerate(rows, 2):
        values = {n: row[i] if i < len(row) else None for i, n in enumerate(names) if n}
        if any(v is not None and str(v).strip() for v in values.values()):
            values['_row'] = number
            result.append(values)
    return result


# Reject missing essential metadata and return a trimmed value.
def required_text(row, name, sheet):
    value = row.get(name)
    if value is None or not str(value).strip():
        raise InputError('MISSING_VALUE', f'{sheet} row {row.get("_row")}: {name} is required')
    return str(value).strip()


# Convert workbook cell values to JSON-compatible metadata.
def json_value(value):
    return value if value is None or isinstance(value, (str, int, float, bool)) else str(value)


class ExcelPipeline(Pipeline):
    # Build the same in-memory structures as Pipeline without opening research caches.
    # Validate the workbook and images and build the verified scorer’s in-memory structures.
    def __init__(self, dataset_root, workbook, app, screenshots=None):
        root = Path(dataset_root).resolve(); workbook = Path(workbook).resolve()
        if not root.is_dir(): raise InputError('MISSING_DATASET', f'Dataset directory does not exist: {root}')
        if not workbook.is_file(): raise InputError('MISSING_WORKBOOK', f'Workbook not found: {workbook}')
        if workbook.suffix.casefold() != '.xlsx': raise InputError('INVALID_WORKBOOK', 'Workbook must be an .xlsx file')
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', app): raise InputError('INVALID_APPLICATION', 'Application ID must contain only letters, numbers, underscores or hyphens')
        if re.fullmatch(r'APP\d+', app, re.IGNORECASE): raise InputError('APPLICATION_COLLISION', 'APP followed by digits is reserved for research applications; choose a different ID such as MYAPP')
        self.data = Path(screenshots).resolve() if screenshots else (root/'screenshots' if (root/'screenshots').is_dir() else root)
        if not self.data.is_dir(): raise InputError('MISSING_SCREENSHOT_DIRECTORY', f'Screenshots directory not found: {self.data}')
        try: wb = load_workbook(workbook, read_only=True, data_only=True)
        except Exception as e: raise InputError('INVALID_WORKBOOK', f'Cannot open workbook: {e}') from e
        self.provenance_warnings = []; self.source_format = ''
        try:
            if {'Screens','Navigation','Flows'}.issubset(wb.sheetnames):
                self.source_format = 'standard'
                screens = sheet_rows(wb['Screens'], {'screen_id','flow_id','role_l1','filename'})
                nav = sheet_rows(wb['Navigation'], {'source_screen','target_screen'})
                flows = sheet_rows(wb['Flows'], {'flow_id','flow_name'})
            elif {'01_Screens','03_Navigation'}.issubset(wb.sheetnames):
                self.source_format = 'research_workbook'
                # These sheets have duplicate display columns; the first fixed block is the source table.
                raw = list(wb['01_Screens'].iter_rows(values_only=True)); expected = ['Screen ID','Screen Name','Screen Role','App','App','flow_id']
                if not raw or list(raw[0][:6]) != expected: raise InputError('INVALID_COLUMNS', '01_Screens: expected original six-column research header')
                screens = [dict(screen_id=r[0],screen_name=r[1],role_l1=r[2],source_app=r[3],status=r[4],flow_id=r[5],app_role_review_notes=r[6] if len(r)>6 else None,previous_screen_role=r[7] if len(r)>7 else None,_row=i) for i,r in enumerate(raw[1:],2) if r[0]]
                raw = list(wb['03_Navigation'].iter_rows(values_only=True))
                if not raw or list(raw[0][:5]) != ['edge_id','flow_id','source_screen_id','target_screen_id','verification_status']: raise InputError('INVALID_COLUMNS', '03_Navigation: expected original five-column research header')
                nav = [dict(edge_id=r[0],flow_id=r[1],source_screen=r[2],target_screen=r[3],status=r[4],_row=i) for i,r in enumerate(raw[1:],2) if r[0]]
                flows = []
                self.provenance_warnings.append('Research workbook taxonomy and navigation display copies are not used for scoring; the workbook remains the source record.')
                self.provenance_warnings.append('Research workbook has no flow names; flow IDs are displayed as identifiers, with flow_name null.')
                self.provenance_warnings.append('Screenshot paths are matched by unique exact filename stem from screen IDs; review the normalized metadata.')
            else:
                raise InputError('MISSING_SHEET', 'Provide Screens, Navigation and Flows sheets (Navigation may be empty), or the supported 01_Screens and 03_Navigation research format')
        finally: wb.close()
        self.screens={}; self.aliases={}; self.memberships=defaultdict(set); self.roles={}; self.flows={}; self.pred=defaultdict(set); self.succ=defaultdict(set); self.edges=defaultdict(set); self.features={}; self.score_cache={}; self.fresh=True
        for row in flows:
            fid=required_text(row,'flow_id','Flows'); name=required_text(row,'flow_name','Flows')
            if fid in self.flows: raise InputError('DUPLICATE_FLOW', f'Duplicate flow_id: {fid}')
            self.flows[fid]={k:json_value(v) for k,v in row.items() if k != '_row'}
            self.flows[fid].update(flow_id=fid,flow_name=name,app_id=app)
        files=defaultdict(list)
        if self.source_format=='research_workbook':
            for f in self.data.rglob('*'):
                if f.is_file() and f.suffix.lower() in ('.png','.jpg','.jpeg','.webp','.bmp','.tif','.tiff'): files[f.stem].append(f)
        source_apps=set(); image_ids=defaultdict(list); self.input_hashes={str(workbook):digest(workbook)}
        for row in screens:
            sid=required_text(row,'screen_id','Screens'); fid=required_text(row,'flow_id','Screens'); raw_role=required_text(row,'role_l1','Screens')
            if sid in self.screens: raise InputError('DUPLICATE_SCREEN', f'Duplicate screen_id: {sid}')
            if self.source_format=='research_workbook':
                if row['status'] != 'Verified': raise InputError('UNVERIFIED_METADATA', f'{sid}: role status must be Verified')
                source_apps.add(required_text(row,'source_app','01_Screens'))
                matches=files[sid]
                if len(matches)!=1: raise InputError('IMAGE_PATH_AMBIGUOUS', f'{sid}: expected exactly one screenshot with this filename stem; found {len(matches)}')
                path=matches[0].resolve()
                if fid not in self.flows: self.flows[fid]=dict(flow_id=fid,flow_name=None,app_id=app)
            else:
                if row.get('app_id') and str(row['app_id']).strip()!=app: raise InputError('CROSS_APPLICATION', f'{sid}: app_id differs from selected application {app}')
                if fid not in self.flows: raise InputError('INVALID_FLOW', f'{sid}: flow_id {fid} is not declared in Flows')
                filename=required_text(row,'filename','Screens'); path=(self.data/filename).resolve()
            if not path.is_relative_to(self.data): raise InputError('INVALID_IMAGE_PATH', f'{sid}: image path escapes screenshots directory')
            if not path.is_file(): raise InputError('MISSING_SCREENSHOT', f'{sid}: screenshot not found: {path}')
            try:
                with Image.open(path) as image: image.verify()
                with Image.open(path) as image: image.load()
            except (OSError, ValueError, Image.DecompressionBombError, UnidentifiedImageError) as e: raise InputError('UNREADABLE_SCREENSHOT', f'{sid}: cannot decode {path}: {e}') from e
            self.input_hashes[str(path)]=digest(path); image_ids[self.input_hashes[str(path)]].append(sid)
            self.screens[sid]={k:json_value(v) for k,v in row.items() if k!='_row'}
            self.screens[sid].update(screen_id=sid,app_id=app,flow_id=fid,image_path=str(path.relative_to(self.data)),role_l1=raw_role)
            self.aliases[sid]=sid; self.memberships[sid].add(fid); self.roles[sid]=role(raw_role)
            if not self.roles[sid]: self.provenance_warnings.append(f'{sid}: unknown role cannot supply role-matched context.')
        if not self.screens: raise InputError('EMPTY_SCREENS','Screens sheet contains no screen records')
        for identical in image_ids.values():
            if len(identical)>1: self.provenance_warnings.append('Byte-identical screenshots retain distinct screen IDs: '+', '.join(identical)+'. Review whether they represent the same identity.')
        if len(source_apps)>1: raise InputError('CROSS_APPLICATION', f'Research workbook contains multiple source applications: {sorted(source_apps)}')
        seen=set()
        for row in nav:
            if any(row.get(k) and str(row[k]).strip()!=app for k in ('app_id','source_app','target_app')): raise InputError('CROSS_APPLICATION', 'Navigation references a different application')
            a=required_text(row,'source_screen','Navigation'); b=required_text(row,'target_screen','Navigation')
            if a not in self.screens or b not in self.screens: raise InputError('UNKNOWN_NAVIGATION_SCREEN', f'Navigation references unknown screen: {a} -> {b}')
            if a==b: raise InputError('INVALID_NAVIGATION','Navigation cannot have a self-edge: '+a)
            if (a,b) in seen: raise InputError('DUPLICATE_NAVIGATION', f'Duplicate directed edge: {a} -> {b}')
            if self.source_format=='research_workbook' and row['status']!='Verified': raise InputError('UNVERIFIED_METADATA', f'Navigation edge {a} -> {b} is not Verified')
            seen.add((a,b)); self.succ[a].add(b); self.pred[b].add(a)
            if self.screens[a]['flow_id']==self.screens[b]['flow_id']: self.edges[self.screens[a]['flow_id']].add((a,b))
        self.navigation=[{k:json_value(v) for k,v in r.items() if k!='_row'} for r in nav]
        self.app=app; self.root=root; self.workbook=workbook
        self.orders={}
        for fid in self.flows:
            group=[s for s in self.screens if self.screens[s]['flow_id']==fid]
            values=[self.screens[s].get('screen_order') for s in group]
            if any(v is not None and str(v).strip() for v in values):
                try:
                    orders=[float(v) for v in values]
                    if any(not __import__('math').isfinite(v) for v in orders) or len(set(orders))!=len(orders): raise ValueError()
                except (ValueError,TypeError): raise InputError('INVALID_SCREEN_ORDER', f'{fid}: screen_order must be present, numeric and unique for every screen')
                group.sort(key=lambda s:float(self.screens[s]['screen_order']))
            else: self.provenance_warnings.append(f'{fid}: screen sequence uses workbook row order; no screen_order supplied.')
            self.orders[fid]=group

    # Preserve verified scoring while accepting arbitrary flow and screen identifiers.
    # Generate requested within-flow pairs using the application-wide reference graph.
    def flow(self, app, flow, scope):
        if app != self.app or flow not in self.flows: raise InputError('INVALID_FLOW', f'Unknown application or flow: {app}/{flow}')
        if scope not in ('all','consecutive'): raise InputError('INVALID_SCOPE', f'Unknown scope: {scope}')
        ids=self.orders[flow]
        pairs=set(itertools.combinations(sorted(ids),2)) if scope=='all' else {key(a,b) for a,b in self.edges[flow]}
        results=[self.pair(app,a,b) for a,b in sorted(pairs)]
        return dict(application_id=app,flow_id=flow,scope=scope,metadata=self.flows[flow],ordered_screens=ids,pairs=results,review_queue=[dict(screen_a=r['screen_a'],screen_b=r['screen_b'],weighted_g3=r['weighted_g3']) for r in sorted(results,key=lambda r:(r['weighted_g3'],r['screen_a'],r['screen_b']))],warnings=self.provenance_warnings+['Review queue is descriptive, not a validated inconsistency classification.'])


# Write a new CSV without overwriting a previous result.
def write_csv(path, rows, fields):
    with path.open('x',encoding='utf-8',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=fields,extrasaction='ignore'); writer.writeheader(); writer.writerows(rows)


# Freshly score the application and export provenance, features, pair evidence, and the selected report.
def export_analysis(p, result, output):
    # Compute every within-application pair with the same method used by pair/flow analysis.
    pairs=[p.pair(p.app,a,b) for a,b in itertools.combinations(sorted(p.screens),2)]
    for sid in p.screens:
        if sid not in p.features: p.traditional(sid,sid)
    if any(not Path(path).is_file() or digest(path)!=hash_value for path,hash_value in p.input_hashes.items()): raise InputError('INPUT_CHANGED','Workbook or screenshots changed during processing')
    out=Path(output).resolve()
    if out.exists(): raise InputError('OUTPUT_EXISTS', f'Choose a new output directory: {out}')
    try: out.mkdir(parents=True,exist_ok=False)
    except OSError as e: raise InputError('OUTPUT_ERROR', f'Cannot create output directory: {e}') from e
    from correct import Config, PARAMS
    source_dir=Path(__file__).resolve().parent
    sources=[source_dir/'pipeline.py', source_dir/'new_dataset.py', *sorted((source_dir/'vendor').rglob('*.py'))]
    provenance=dict(application_id=p.app,dataset_root=str(p.root),workbook=str(p.workbook),screenshots_root=str(p.data),source_format=p.source_format,input_sha256=p.input_hashes,source_sha256={str(f.relative_to(source_dir)):digest(f) for f in sources},python=sys.version,dependencies=dependency_versions(),extractor_config=asdict(Config()),gradient_correction=PARAMS,scoring=dict(tau=10,edge='M1',layout_grid=[4,8],navigation_weight=0.3,role_weight=0.2))
    result['provenance']=provenance
    normalized=dict(provenance=provenance,flows=list(p.flows.values()),screens=list(p.screens.values()),navigation=p.navigation,warnings=p.provenance_warnings)
    validation=dict(status='valid',screens=len(p.screens),flows=len(p.flows),navigation_edges=len(p.navigation),warnings=p.provenance_warnings,provenance=provenance)
    for name,obj in [('dataset_validation.json',validation),('normalized_metadata.json',normalized),('flow_analysis.json',result)]:
        with (out/name).open('x',encoding='utf-8') as f: json.dump(obj,f,indent=2,ensure_ascii=False,allow_nan=False); f.write('\n')
    feature_rows=[]
    for sid in sorted(p.screens):
        f=p.features[sid]; feature_rows.append(dict(screen_id=sid,app_id=p.app,flow_id=p.screens[sid]['flow_id'],role_l1=p.roles[sid],foreground_coverage=f['foreground_coverage'],edge_density=f['edge_density'],palette_json=json.dumps(f['palette'],separators=(',',':')),boxes_json=json.dumps(f['boxes'],separators=(',',':')),**{f'cell_{i:02d}':v for i,v in enumerate(f['layout'])}))
    write_csv(out/'screen_features.csv',feature_rows,list(feature_rows[0]))
    traditional=[]; g3=[]
    for r in pairs:
        t=r['traditional']; n=r['context']['navigation']; role_context=r['context']['role']
        common=dict(application_id=r['application_id'],screen_a=r['screen_a'],screen_b=r['screen_b'],color=t['color'],density=t['density'],layout=t['layout'],traditional=t['composite'])
        traditional.append(common)
        g3.append(dict(common,navigation=n['score'],role=role_context['score'],navigation_available=n['available'],role_available=role_context['available'],weighted_g3=r['weighted_g3'],delta_g3_minus_traditional=r['delta_g3_minus_traditional'],navigation_references_json=json.dumps(n['references'],separators=(',',':')),role_references_json=json.dumps(role_context['references'],separators=(',',':')),warnings_json=json.dumps(r['warnings'],separators=(',',':'))))
    traditional_fields=['application_id','screen_a','screen_b','color','density','layout','traditional']; fields=traditional_fields+['navigation','role','navigation_available','role_available','weighted_g3','delta_g3_minus_traditional','navigation_references_json','role_references_json','warnings_json']
    write_csv(out/'traditional_pairwise_scores.csv',traditional,traditional_fields); write_csv(out/'g3_pairwise_scores.csv',g3,fields)
    selected={key(r['screen_a'],r['screen_b']) for r in result.get('pairs',[result])}
    write_csv(out/'flow_analysis.csv',sorted([r for r in g3 if key(r['screen_a'],r['screen_b']) in selected],key=lambda r:(r['weighted_g3'],r['screen_a'],r['screen_b'])),fields)
    (out/'execution_log.txt').write_text(f'Validated {len(p.screens)} screens, {len(p.flows)} flows and {len(p.navigation)} directed edges.\nFreshly extracted {len(p.features)} screens and scored {len(pairs)} application pairs.\nWorkbook and screenshot hashes verified unchanged after calculation.\n',encoding='utf-8')
    return out
