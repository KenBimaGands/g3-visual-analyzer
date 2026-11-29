import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from importlib.metadata import PackageNotFoundError
from openpyxl import Workbook
from PIL import Image
from g3_pipeline.new_dataset import ExcelPipeline, InputError, dependency_versions
from g3_pipeline.pipeline import Pipeline


# Build an independent multi-flow workbook and synthetic screenshots in a temporary directory.
def fixture(root, extra=False, edges=True):
    root=Path(root); (root/'screenshots').mkdir(exist_ok=True)
    items=[('A','F1','x'),('B','F1','y'),('C','F2','z'),('D','F2','z')]
    if extra: items.append(('E','F2','x'))
    wb=Workbook(); s=wb.active; s.title='Screens'; s.append(['screen_id','flow_id','role_l1','filename','screen_order','role_l2'])
    for i,(sid,flow,role) in enumerate(items):
        s.append([sid,flow,role,sid+'.png',i,'metadata only'])
        Image.new('RGB',(12,16),(i*30,80,120)).save(root/'screenshots'/f'{sid}.png')
    n=wb.create_sheet('Navigation'); n.append(['source_screen','target_screen']);
    if edges: n.append(['A','C']); n.append(['B','D'])
    f=wb.create_sheet('Flows'); f.append(['flow_id','flow_name']); f.append(['F1','First']); f.append(['F2','Second'])
    path=root/'metadata.xlsx'; wb.save(path); return path


class ExcelInputTests(unittest.TestCase):
    def test_opencv_dependency_variants(self):
        def lookup(name):
            if name=='opencv-python': raise PackageNotFoundError(name)
            return '1.0'
        with patch('g3_pipeline.new_dataset.version',side_effect=lookup):
            dependencies=dependency_versions()
        self.assertEqual(dependencies['opencv-python-headless'],'1.0')
        self.assertNotIn('opencv-python',dependencies)
        with patch('g3_pipeline.new_dataset.version',return_value='2.0'):
            self.assertEqual(dependency_versions()['opencv-python'],'2.0')
    # Create an isolated dataset directory for each test.
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
    # Remove the temporary test dataset.
    def tearDown(self): self.tmp.cleanup()
    # Load the temporary dataset through the Excel adapter.
    def load(self,**kwargs): return ExcelPipeline(self.root,self.root/'metadata.xlsx','NEW_TEST',**kwargs)
    # Check documented cross-flow neighbors, role references, and pair scopes.
    def test_context_and_flow(self):
        fixture(self.root,extra=True)
        p=self.load()
        # Mock only expensive pairwise pixel scoring to isolate reference selection rules.
        mock=lambda self,a,b: dict(color_similarity=.5,foreground_similarity=.5,edge_similarity=.5,density_similarity=.5,layout_similarity=.5,traditional_similarity=.5)
        with patch.object(Pipeline,'traditional',mock):
            result=p.pair('NEW_TEST','A','B')
            self.assertTrue(result['context']['navigation']['available']); self.assertTrue(result['context']['role']['available'])
            self.assertEqual([(x['reference_a'],x['reference_b']) for x in result['context']['navigation']['references']],[('C','D')])
            self.assertIn('E',[x['reference_b'] for x in result['context']['role']['references']])
            self.assertEqual(len(p.flow('NEW_TEST','F1','all')['pairs']),1)
            self.assertEqual(len(p.flow('NEW_TEST','F1','consecutive')['pairs']),0)
            self.assertEqual(result,p.pair('NEW_TEST','B','A'))
        # With no extra same-role screen, both targets lack role references but navigation remains.
        del p.screens['E']; del p.roles['E']
        with patch.object(Pipeline,'traditional',mock):
            result=p.pair('NEW_TEST','A','B'); self.assertTrue(result['context']['navigation']['available']); self.assertFalse(result['context']['role']['available'])
        p.succ.clear(); p.pred.clear()
        with patch.object(Pipeline,'traditional',mock):
            result=p.pair('NEW_TEST','A','B'); self.assertFalse(result['context']['navigation']['available']); self.assertFalse(result['context']['role']['available'])
            result=p.pair('NEW_TEST','C','D'); self.assertFalse(result['context']['role']['available'])
    # Confirm empty navigation falls back while role context remains available.
    def test_role_only_empty_navigation(self):
        fixture(self.root,extra=True,edges=False); p=self.load()
        with patch.object(Pipeline,'traditional',lambda self,a,b: dict(color_similarity=.5,foreground_similarity=.5,edge_similarity=.5,density_similarity=.5,layout_similarity=.5,traditional_similarity=.5)):
            result=p.pair('NEW_TEST','A','B'); self.assertFalse(result['context']['navigation']['available']); self.assertTrue(result['context']['role']['available'])
    # Reject malformed metadata, missing screenshots, and corrupt screenshots.
    def test_validation_errors(self):
        path=fixture(self.root)
        from openpyxl import load_workbook
        cases=[('duplicate','DUPLICATE_SCREEN'),('unknown','UNKNOWN_NAVIGATION_SCREEN'),('duplicate_edge','DUPLICATE_NAVIGATION'),('flow','INVALID_FLOW'),('missing_sheet','MISSING_SHEET'),('columns','INVALID_COLUMNS'),('cross','CROSS_APPLICATION')]
        original=path.read_bytes()
        for case,code in cases:
            path.write_bytes(original); w=load_workbook(path)
            if case=='duplicate': w['Screens'].append(['A','F1','x','A.png'])
            elif case=='unknown': w['Navigation'].append(['A','NOPE'])
            elif case=='duplicate_edge': w['Navigation'].append(['A','C'])
            elif case=='flow': w['Screens']['B2']='NOT_A_FLOW'
            elif case=='missing_sheet': del w['Navigation']
            elif case=='columns': w['Screens']['A1']='wrong'
            elif case=='cross': w['Screens']['G1']='app_id'; w['Screens']['G2']='OTHER_APP'
            w.save(path)
            with self.assertRaises(InputError) as error: self.load()
            self.assertEqual(error.exception.code,code)
        path.write_bytes(original); (self.root/'screenshots'/'A.png').unlink()
        with self.assertRaises(InputError) as error: self.load()
        self.assertEqual(error.exception.code,'MISSING_SCREENSHOT')
        (self.root/'screenshots'/'A.png').write_text('not an image')
        with self.assertRaises(InputError) as error: self.load()
        self.assertEqual(error.exception.code,'UNREADABLE_SCREENSHOT')
    # Run the real CLI twice and verify deterministic reports and structured errors.
    def test_end_to_end_and_errors(self):
        fixture(self.root,extra=True)
        def run(output, workbook='metadata.xlsx'):
            return subprocess.run([sys.executable,'-m','g3_pipeline.cli','--dataset-root',str(self.root),'--workbook',str(self.root/workbook),'--output',str(output),'flow','--app','NEW_TEST','--flow','F1','--scope','all'],capture_output=True,text=True,env=os.environ.copy())
        a=run(self.root/'out1'); b=run(self.root/'out2'); self.assertEqual(a.returncode,0,a.stderr); self.assertEqual(b.returncode,0,b.stderr)
        x=json.loads((self.root/'out1'/'flow_analysis.json').read_text()); y=json.loads((self.root/'out2'/'flow_analysis.json').read_text()); self.assertEqual(x,y)
        for name in ['dataset_validation.json','normalized_metadata.json','screen_features.csv','traditional_pairwise_scores.csv','g3_pairwise_scores.csv','flow_analysis.json','flow_analysis.csv','execution_log.txt']: self.assertTrue((self.root/'out1'/name).exists())
        bad=run(self.root/'out3','missing.xlsx'); self.assertEqual(bad.returncode,2); self.assertEqual(json.loads(bad.stderr.splitlines()[-1])['code'],'MISSING_WORKBOOK')

if __name__=='__main__': unittest.main()
