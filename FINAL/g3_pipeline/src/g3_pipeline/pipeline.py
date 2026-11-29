"""Traditional and original weighted G3 over the verified local research dataset."""
import csv
import hashlib
import itertools
import json
import math
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DATA = ROOT / 'FINAL/screenshots'
DEFAULT_RESULTS = ROOT / 'FINAL/results'
VENDOR = Path(__file__).resolve().parent / 'vendor'
sys.path[:0] = [str(VENDOR), str(VENDOR / 'experiments/final_baseline_correction')]


# Read a CSV into dictionaries keyed by its column headers.
def read(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


# Compute a file fingerprint used to detect changed research inputs.
def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# Normalize a Level-1 role; unknown or ambiguous roles cannot supply context.
def role(value):
    value = str(value or '').strip().casefold()
    return '' if value in ('', 'unknown', 'ambiguous', 'none', 'n/a') else value


# Order two screen IDs so the same unordered pair has one cache key.
def key(a, b):
    return tuple(sorted((a, b)))


# Return G3 by adding each available context adjustment; missing weight stays with T.
def blend(t, n, r):
    return t + (0.3 * (n - t) if n is not None else 0) + (0.2 * (r - t) if r is not None else 0)


class Pipeline:
    # Load and validate provenance, canonical screens, verified graph edges, roles, and score caches.
    def __init__(self, data=DEFAULT_DATA, results=DEFAULT_RESULTS, fresh=False, recompute=False):
        # Resolve locations once; fresh mode bypasses saved features and scores.
        self.data, self.results, self.fresh = Path(data).resolve(), Path(results).resolve(), fresh
        self.screens = {}; self.aliases = {}; self.memberships = defaultdict(set)
        self.pred = defaultdict(set); self.succ = defaultdict(set); self.edges = defaultdict(set)
        manifest = self.data / 'metadata/screens.csv'
        workbook = self.data / 'Mobile UI Dataset — Screens & Navigation_L2draft.xlsx'
        config = json.loads((self.results / 'traditional_pairwise_orientation_corrected/configuration.json').read_text())
        # The cached features are valid only for exactly the inputs used in the corrected run.
        self.provenance_warnings = []
        # Match each input against the recorded run; report the known workbook change.
        for rel, expected in config['input_sha256'].items():
            p = ROOT / rel
            if str(rel).startswith('FINAL/screenshots/'):
                p = self.data / Path(rel).relative_to('FINAL/screenshots')
            if not p.is_file(): raise ValueError(f'Missing provenance input: {p}')
            if digest(p) != expected:
                if p == workbook: self.provenance_warnings.append('Workbook differs from the corrected Traditional run; verify metadata against Experiment 5 before use.')
                else: raise ValueError(f'Input provenance mismatch: {p}')
        # Canonical IDs represent unique images; byte-identical aliases add flow memberships.
        for row in read(manifest):
            sid = row['screen_id']
            if sid in self.aliases: raise ValueError(f'Duplicate screen: {sid}')
            path = (self.data / row['image_path']).resolve()
            if not path.is_relative_to(self.data) or not path.is_file(): raise ValueError(f'Invalid image: {sid}')
            self.screens[sid] = row; self.aliases[sid] = sid; self.memberships[sid].add(row['flow_id'])
            for rel in re.findall(r'\[alias:([^\]]+)\]', row['notes']):
                alias_path = (self.data / rel).resolve(); alias = alias_path.stem
                if not alias_path.is_relative_to(self.data) or not alias_path.is_file() or digest(alias_path) != digest(path) or alias in self.aliases:
                    raise ValueError(f'Invalid alias: {rel}')
                self.aliases[alias] = sid; self.memberships[sid].add('-'.join(alias.split('-')[:2]))
        # Use verified workbook roles and directed navigation rather than draft L2 categories.
        wb = openpyxl.load_workbook(workbook, read_only=True, data_only=True)
        rows = [r for r in wb['01_Screens'].iter_rows(min_row=2, values_only=True) if r[0]]
        nav = [r for r in wb['03_Navigation'].iter_rows(min_row=2, values_only=True) if r[0]]
        wb.close(); source = {r[0]: r for r in rows}
        if len(source) != len(rows) or set(source) != set(self.aliases): raise ValueError('Workbook inventory mismatch')
        self.roles = {}
        for alias, sid in self.aliases.items():
            row = source[alias]
            if row[4] != 'Verified' or row[3] != self.screens[sid]['app_id'] or row[5] not in self.memberships[sid] or role(row[2]) != role(source[sid][2]):
                raise ValueError(f'Invalid role or membership: {alias}')
            self.roles[sid] = role(row[2])
        # Construct same-app predecessor and successor sets, preserving flow-specific edges.
        for row in nav:
            if row[4] != 'Verified' or row[2] not in self.aliases or row[3] not in self.aliases: raise ValueError('Invalid navigation record')
            a, b = self.aliases[row[2]], self.aliases[row[3]]
            if a == b or self.screens[a]['app_id'] != self.screens[b]['app_id'] or row[1] not in self.memberships[a] or row[1] not in self.memberships[b]:
                raise ValueError('Invalid navigation endpoints or flow')
            self.succ[a].add(b); self.pred[b].add(a); self.edges[row[1]].add((a, b))
        self.flows = {r['flow_id']: r for r in read(self.data / 'metadata/flows.csv')}
        # Each saved screen feature contains its palette, density values, and 32 grid cells.
        cache = read(self.results / 'traditional_pairwise_orientation_corrected/screen_features.csv')
        self.features = {r['screen_id']: {'palette': json.loads(r['palette_json']), 'foreground_coverage': float(r['foreground_coverage']), 'edge_density': float(r['edge_density']), 'layout': [float(r[f'cell_{i:02d}']) for i in range(32)]} for r in cache}
        if len(self.features) != len(cache) or set(self.features) != set(self.screens): raise ValueError('Feature cache inventory mismatch')
        self.score_cache = {}
        # Default mode reads the corrected pair cache; recompute mode uses the feature cache.
        if not fresh and not recompute:
            for r in read(self.results / 'traditional_pairwise_orientation_corrected/traditional_pairwise_scores.csv'):
                k = key(r['screen_a'], r['screen_b'])
                if k in self.score_cache or any(s not in self.screens or self.screens[s]['app_id'] != r['app_id'] for s in k): raise ValueError('Invalid score cache')
                self.score_cache[k] = {name: float(r[name]) for name in ('color_similarity', 'foreground_similarity', 'edge_similarity', 'density_similarity', 'layout_similarity', 'traditional_similarity')}
            expected = {key(a, b) for a, b in itertools.combinations(sorted(self.screens), 2) if self.screens[a]['app_id'] == self.screens[b]['app_id']}
            if set(self.score_cache) != expected or any(not math.isfinite(v) or not 0 <= v <= 1 for r in self.score_cache.values() for v in r.values()): raise ValueError('Invalid score cache universe or value')
        if fresh:
            self.features = {}

    # Return cached pair scores or calculate them from cached/fresh visual features.
    def traditional(self, a, b):
        k = key(a, b)
        if k not in self.score_cache:
            from correct import Config, extract, load_image, correct_mask, geometry, validate
            from pairwise_baseline import palette_data, color_distance
            from composite_baseline import score
            import numpy as np
            # In fresh mode, extract only screens needed for this target or its references.
            for sid in k:
                if sid not in self.features:
                    # Honor EXIF orientation, extract features, then apply the approved mask correction.
                    rgb, _ = load_image(self.data / self.screens[sid]['image_path'], Config())
                    if min(rgb.shape[:2]) < 8: raise ValueError('Image too small for 4 x 8 grid')
                    base, mask, _ = extract(rgb); corrected, _ = correct_mask(rgb, mask, enabled=True)
                    boxes, layout = geometry(corrected, Config().min_component_area)
                    f = dict(base, foreground_coverage=float(corrected.mean()), boxes=boxes, layout=layout); validate(f)
                    self.features[sid] = f
            x, y = (self.features[sid] for sid in k)
            # Compare CIELAB palettes with EMD, then combine color, density, and layout.
            emd = color_distance(palette_data(x['palette']), palette_data(y['palette']))
            s = score(emd, x['foreground_coverage'], y['foreground_coverage'], x['edge_density'], y['edge_density'], float(np.mean(np.abs(np.array(x['layout'])-np.array(y['layout'])))), 10, 'M1')
            self.score_cache[k] = {name: s['composite_similarity' if name == 'traditional_similarity' else name] for name in ('color_similarity','foreground_similarity','edge_similarity','density_similarity','layout_similarity','traditional_similarity')}
        return self.score_cache[k]

    # Score one canonical within-app pair, retaining the comparisons that support each context.
    def pair(self, app, screen_a, screen_b):
        if screen_a not in self.aliases or screen_b not in self.aliases: raise ValueError('Unknown screen ID')
        # Canonicalize aliases and reject self-pairs or screens from another application.
        a, b = key(self.aliases[screen_a], self.aliases[screen_b])
        if a == b: raise ValueError('Targets must be distinct canonical screens')
        if any(self.screens[x]['app_id'] != app for x in (a,b)): raise ValueError('Unknown application or cross-application targets')
        traditional = self.traditional(a,b); t = traditional['traditional_similarity']; nav = []; refs = []
        # Compare predecessor-to-predecessor and successor-to-successor neighbors only.
        for direction, adj in [('predecessor',self.pred),('successor',self.succ)]:
            for u in sorted(adj[a]):
                for v in sorted(adj[b]):
                    # A navigation comparison needs two distinct neighbors with the same known role.
                    if u == v or not self.roles[u] or self.roles[u] != self.roles[v]: continue
                    if self.screens[u]['app_id'] != app or self.screens[v]['app_id'] != app: raise ValueError('Cross-app navigation')
                    nav.append(dict(direction=direction, reference_a=u, reference_b=v, reference_role_a=self.roles[u], reference_role_b=self.roles[v], traditional_similarity=self.traditional(u,v)['traditional_similarity']))
        # Build same-app, same-role references for each endpoint, excluding both targets.
        means = []
        for x in (a,b):
            group = []
            for z in sorted(self.screens):
                if self.screens[z]['app_id'] == app and z not in (a,b) and self.roles[x] and self.roles[z] == self.roles[x]:
                    group.append(dict(target_endpoint=x, reference_a=x, reference_b=z, reference_role_a=self.roles[x], reference_role_b=self.roles[z], traditional_similarity=self.traditional(x,z)['traditional_similarity']))
            if group: means.append(statistics.mean(q['traditional_similarity'] for q in group)); refs.extend(group)
        # N averages all eligible neighbor comparisons; R averages available endpoint means.
        n = statistics.mean(q['traditional_similarity'] for q in nav) if nav else None
        r = statistics.mean(means) if means else None
        # Apply fixed context weights; missing context falls back to the Traditional score.
        g = blend(t,n,r); warnings = list(self.provenance_warnings)
        if n is None: warnings.append('Navigation context unavailable; its weight falls back to Traditional.')
        if r is None: warnings.append('Role context unavailable; its weight falls back to Traditional.')
        if not self.roles[a] or not self.roles[b]: warnings.append('At least one target has an unknown role.')
        return dict(application_id=app, screen_a=a, screen_b=b, screen_a_path=str(self.data/self.screens[a]['image_path']), screen_b_path=str(self.data/self.screens[b]['image_path']), traditional={'color':traditional['color_similarity'], 'density':traditional['density_similarity'], 'layout':traditional['layout_similarity'], 'composite':t}, context={'navigation':{'available':n is not None,'score':n,'references':nav},'role':{'available':r is not None,'score':r,'references':refs}}, weighted_g3=g, delta_g3_minus_traditional=g-t, warnings=warnings)

    # Generate the selected flow’s target pairs; context still searches the entire application.
    def flow(self, app, flow, scope):
        flow = flow if flow.startswith(app+'-') else app+'-'+flow
        if flow not in self.flows or self.flows[flow]['app_id'] != app: raise ValueError('Unknown flow or application')
        if scope not in ('all','consecutive'): raise ValueError('Unknown scope')
        # Screen capture IDs establish flow order; aliases resolve to one canonical identity.
        ordered = []
        for alias in sorted(self.aliases):
            sid = self.aliases[alias]
            if '-'.join(alias.split('-')[:2]) == flow and sid not in ordered: ordered.append(sid)
        # Flow selection changes target pairs only, never the app-wide context pool.
        pairs = set(itertools.combinations(sorted(ordered),2)) if scope == 'all' else {key(a,b) for a,b in self.edges[flow]}
        results = [self.pair(app,a,b) for a,b in sorted(pairs)]
        return dict(application_id=app, flow_id=flow, scope=scope, metadata=self.flows[flow], ordered_screens=ordered, pairs=results, review_queue=[{'screen_a':r['screen_a'],'screen_b':r['screen_b'],'weighted_g3':r['weighted_g3']} for r in sorted(results,key=lambda x:(x['weighted_g3'],x['screen_a'],x['screen_b']))], warnings=['Review queue is descriptive, not a validated inconsistency classification.', 'Flow metadata verification status: '+self.flows[flow]['verification_status']])
