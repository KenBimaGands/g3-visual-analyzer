import csv
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

PROJECT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT/'dashboard'))
from dashboard_adapter import uploaded_dataset, extract_zip, save_upload, pair_rows, weight_explanation, low_score, review_row_style
from g3_pipeline.new_dataset import InputError
from test_new_dataset import fixture
from streamlit.testing.v1 import AppTest


class DashboardHelpers(unittest.TestCase):
    def test_zip_and_upload_validation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); data=root/'source'; data.mkdir(); fixture(data,extra=True)
            archive=io.BytesIO()
            with zipfile.ZipFile(archive,'w') as z:
                for f in data.rglob('*'):
                    if f.is_file(): z.write(f,'project/'+str(f.relative_to(data)))
            dest=root/'upload';dest.mkdir();p=uploaded_dataset(dest,'NEW_TEST',archive=archive.getvalue())
            self.assertEqual((len(p.screens),len(p.flows),len(p.navigation)),(5,2,2))
            self.assertTrue(all((p.data/x['image_path']).is_file() for x in p.screens.values()))
            separate=root/'separate';separate.mkdir()
            p=uploaded_dataset(separate,'NEW_TEST',workbook=('metadata.xlsx',(data/'metadata.xlsx').read_bytes()),images=[(f.name,f.read_bytes()) for f in (data/'screenshots').iterdir()])
            self.assertEqual(len(p.screens),5)
            with self.assertRaises(InputError): save_upload(separate,'../outside.png',b'x')
            with self.assertRaises(InputError): save_upload(separate,'screenshots/A.png',b'x')
            bad=io.BytesIO()
            with zipfile.ZipFile(bad,'w') as z: z.writestr('../escape.png',b'bad')
            with self.assertRaises(InputError): extract_zip(root/'bad',bad.getvalue())
            self.assertFalse((root/'escape.png').exists())
            link=io.BytesIO()
            with zipfile.ZipFile(link,'w') as z:
                info=zipfile.ZipInfo('link.png');info.create_system=3;info.external_attr=(0o120777<<16);z.writestr(info,'../outside')
            with self.assertRaises(InputError): extract_zip(root/'links',link.getvalue())
            with self.assertRaises(InputError): uploaded_dataset(root/'empty','NEW_TEST',archive=b'not zip')

    # Ranking preserves the original scores and puts the lowest G3 first.
    def test_pair_review_order(self):
        screens={'A':{'role_l1':'a'},'B':{'role_l1':'b'},'C':{'role_l1':'c'}}
        def pair(a,b,g3,color):
            return {'screen_a':a,'screen_b':b,'traditional':{'composite':0.5,'color':color,'density':0.6,'layout':0.4},'context':{'navigation':{'available':False,'score':None},'role':{'available':False,'score':None}},'weighted_g3':g3,'delta_g3_minus_traditional':g3-0.5}
        rows=pair_rows([pair('A','B',0.523,0.3893),pair('A','C',0.488,0.3143)],screens)
        self.assertEqual([r['weighted_g3'] for r in rows],[0.488,0.523])
        self.assertEqual([r['color'] for r in rows],[0.3143,0.3893])
        self.assertEqual([r['g3_warning'] for r in rows],['⚠ Low G3',''])
        self.assertTrue(all(r['traditional_warning']=='' for r in rows))
        self.assertTrue(all(r['color_warning']=='⚠ Low color' and r['layout_warning']=='⚠ Low layout' for r in rows))
        self.assertTrue(all(r['density_warning']=='' and r['navigation_warning']=='' and r['role_warning']=='' for r in rows))
        self.assertTrue(low_score(0.4999))
        self.assertFalse(low_score(0.5))
        self.assertFalse(low_score(None))
        import pandas as pd
        row=pd.Series(rows[0]); styles=dict(zip(row.index,review_row_style(row)))
        self.assertIn('#a50f15',styles['flow'])
        self.assertIn('#a50f15',styles['color'])
        self.assertIn('color',row['low_scores'])
        self.assertIn('#a50f15',styles['low_scores'])
        self.assertEqual(styles['density'],'')
        self.assertEqual(styles['navigation'],'')

    def test_weights_and_precision(self):
        for n,r,expected in [(True,True,'50% Traditional + 30% Navigation + 20% Role.'),(True,False,'70% Traditional + 30% Navigation'),(False,True,'80% Traditional + 20% Role'),(False,False,'100% Traditional')]:
            p={'context':{'navigation':{'available':n},'role':{'available':r}}}
            self.assertTrue(weight_explanation(p).startswith(expected))


class DashboardInteraction(unittest.TestCase):
    def test_scoring_guide_navigation(self):
        app=AppTest.from_file(str(PROJECT/'dashboard/app.py'),default_timeout=30).run()
        self.assertTrue(any(r.label=='Explore' for r in app.sidebar.radio))
        self.assertTrue(any(e.label=='Prepare a dataset' for e in app.expander))
        self.assertFalse(any(e.label=='Prepare a dataset' for e in app.sidebar.expander))
        self.assertTrue(any(t.value=='Consistency dashboard' for t in app.title))
        next(r for r in app.sidebar.radio if r.label=='Explore').set_value('How scoring works').run()
        self.assertFalse(app.exception)
        self.assertTrue(any(t.value=='How scoring works' for t in app.title))
        self.assertTrue(any('0.50 × Traditional' in c.value for c in app.code))
        next(r for r in app.sidebar.radio if r.label=='Explore').set_value('Analyzer').run()
        self.assertFalse(app.exception)
        self.assertTrue(any(b.label=='Validate dataset' for b in app.button))

    def test_existing_dataset_flow_and_exports(self):
        app=AppTest.from_file(str(PROJECT/'dashboard/app.py'),default_timeout=180).run()
        self.assertFalse(app.exception)
        app.button[0].click().run(timeout=180)
        self.assertFalse(app.exception)
        p=app.session_state['pipeline']; self.assertEqual((len(p.screens),len(p.flows)),(29,3))
        self.assertEqual(sum(1 for _ in __import__('itertools').combinations(p.screens,2)),406)
        self.assertTrue(any('Byte-identical' in x for x in p.provenance_warnings))
        self.assertTrue(any('workbook row order' in x for x in p.provenance_warnings))
        self.assertEqual(p.orders['APP01-FLOW01'][0],'APP01-FLOW01-S01')
        self.assertTrue((p.data/p.screens[p.orders['APP01-FLOW01'][0]]['image_path']).is_file())
        self.assertEqual(app.selectbox[1].value,'APP01-FLOW01')
        app.button[-1].click().run(timeout=180)
        self.assertFalse(app.exception)
        _,_,result,files=app.session_state['analysis']; self.assertEqual(len(result['pairs']),66)
        rows=pair_rows(result['pairs'],p.screens)
        flag_fields=('color_warning','density_warning','layout_warning','traditional_warning','navigation_warning','role_warning','g3_warning')
        expected=sum(any(row[name] for name in flag_fields) for row in rows)
        self.assertEqual(next(m.value for m in app.metric if m.label=='Pairs with low scores'),str(expected))
        next(b for b in app.button if b.label=='Find pairs low in both methods').click().run(timeout=180)
        self.assertFalse(app.exception)
        self.assertEqual(next(s for s in app.selectbox if s.label=='Review warnings').value,'Both warnings')
        displayed=next(df.value for df in app.dataframe if 'traditional_warning' in df.value.columns)
        self.assertTrue((displayed['traditional']<0.5).all() and (displayed['weighted_g3']<0.5).all())
        saved=json.loads((PROJECT/'my_application/stage_02_analysis_v4/flow_analysis.json').read_text())
        self.assertEqual([(r['screen_a'],r['screen_b'],r['traditional'],r['context'],r['weighted_g3']) for r in result['pairs']],[(r['screen_a'],r['screen_b'],r['traditional'],r['context'],r['weighted_g3']) for r in saved['pairs']])
        exported=json.loads(files['flow_analysis.json']); self.assertEqual(exported,result)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(files['g3_pairwise_scores.csv'].decode())))),406)
        queue=list(csv.DictReader(io.StringIO(files['review_queue.csv'].decode())))
        self.assertEqual(len(queue),66)
        self.assertEqual([float(r['weighted_g3']) for r in queue],sorted(r['weighted_g3'] for r in result['pairs']))
        self.assertEqual(len(json.loads(files['context_evidence.json'])['pairs']),66)
        self.assertEqual(json.loads(files['dataset_validation.json'])['screens'],29)
        self.assertTrue(any('Pair detail' in x.value for x in app.markdown))
        app.radio[-1].set_value('Documented consecutive transitions only').run(timeout=180)
        self.assertFalse(app.exception)
        self.assertNotEqual(app.session_state['analysis'][:2],('APP01-FLOW01','consecutive'))
        self.assertTrue(any('Analyze flow' in b.label for b in app.button))
        app.selectbox[1].select('APP01-FLOW02').run(timeout=180)
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox[1].value,'APP01-FLOW02')

    def test_structured_error_display(self):
        app=AppTest.from_file(str(PROJECT/'dashboard/app.py'),default_timeout=30).run()
        app.text_input[0].set_value('APP01')
        app.button[0].click().run(timeout=30)
        self.assertFalse(app.exception)
        self.assertTrue(any('APPLICATION_COLLISION' in e.value for e in app.error))

if __name__=='__main__': unittest.main()
