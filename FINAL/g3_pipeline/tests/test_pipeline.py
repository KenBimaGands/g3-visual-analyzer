import csv
import itertools
import math
import unittest
from collections import Counter, defaultdict
from pathlib import Path
from g3_pipeline.pipeline import Pipeline, blend, read, key, digest, ROOT

RESULTS = ROOT/'FINAL/results'
G3 = RESULTS/'expert_evaluation/experiment_05_original_g3'

class Regression(unittest.TestCase):
    @classmethod
    # Create one pipeline that recalculates scores from cached features for the regression suite.
    def setUpClass(cls):
        cls.p = Pipeline(recompute=True)

    # Compare every corrected Traditional score, G3 score, availability flag, and reference with saved results.
    def test_all_scores_and_evidence(self):
        p=self.p
        traditional=read(RESULTS/'traditional_pairwise_orientation_corrected/traditional_pairwise_scores.csv')
        original=read(RESULTS/'traditional_pairwise/traditional_pairwise_scores.csv')
        g3=read(G3/'g3_pairwise_scores.csv')
        saved_refs=defaultdict(list)
        for r in read(G3/'g3_context_references.csv'):
            saved_refs[(r['screen_a'],r['screen_b'])].append(r)
        before={str(path):digest(path) for path in [RESULTS/'traditional_pairwise_orientation_corrected/traditional_pairwise_scores.csv',G3/'g3_pairwise_scores.csv',G3/'g3_context_references.csv',p.data/'metadata/screens.csv',p.data/'Mobile UI Dataset — Screens & Navigation_L2draft.xlsx']}
        flags=Counter(); max_t=0.; max_g=0.; old_changed=0
        old={key(r['screen_a'],r['screen_b']):r for r in original}
        for t, expected in zip(traditional,g3):
            self.assertEqual((t['screen_a'],t['screen_b']), (expected['screen_a'],expected['screen_b']))
            a,b=t['screen_a'],t['screen_b']; actual=p.pair(t['app_id'],a,b)
            for col in ('color_similarity','foreground_similarity','edge_similarity','density_similarity','layout_similarity','traditional_similarity'):
                d=abs(p.traditional(a,b)[col]-float(t[col])); max_t=max(max_t,d); self.assertLessEqual(d,1e-12)
            d=abs(actual['weighted_g3']-float(expected['g3_similarity'])); max_g=max(max_g,d); self.assertLessEqual(d,1e-12)
            n=actual['context']['navigation']; r=actual['context']['role']
            self.assertEqual(n['available'],expected['navigation_available']=='True'); self.assertEqual(r['available'],expected['role_available']=='True')
            for ctx, field in [(n,'navigation_context'),(r,'functional_role_context')]:
                if ctx['available']: self.assertAlmostEqual(ctx['score'],float(expected[field]),delta=1e-12)
            actual_refs=[]
            for name,ctx in [('navigation',n),('functional_role',r)]:
                for x in ctx['references']:
                    self.assertEqual(p.screens[x['reference_a']]['app_id'],t['app_id']); self.assertEqual(p.screens[x['reference_b']]['app_id'],t['app_id'])
                    actual_refs.append((name,x.get('direction',''),x.get('target_endpoint',''),x['reference_a'],x['reference_b'],x['reference_role_a'],x['reference_role_b'],x['traditional_similarity']))
            expected_refs=[(x['context'],x['direction'],x['target_endpoint'],x['reference_a'],x['reference_b'],x['reference_role_a'],x['reference_role_b'],float(x['traditional_similarity'])) for x in saved_refs[(a,b)]]
            self.assertEqual(len(actual_refs),len(expected_refs))
            for x,y in zip(actual_refs,expected_refs):
                self.assertEqual(x[:-1],y[:-1]); self.assertAlmostEqual(x[-1],y[-1],delta=1e-12)
            self.assertEqual(actual,p.pair(t['app_id'],b,a))
            flags[(n['available'],r['available'])]+=1
            old_changed += abs(float(t['traditional_similarity'])-float(old[key(a,b)]['traditional_similarity']))>1e-12
        self.assertEqual(len(g3),1783); self.assertEqual(flags,Counter({(True,True):258,(True,False):42,(False,True):1427,(False,False):56}))
        self.assertEqual(before,{path:digest(path) for path in before})
        print(f'REGRESSION pairs={len(g3)} max_traditional={max_t:.17g} max_g3={max_g:.17g} availability={dict(flags)} old_changed={old_changed}',flush=True)

    # Check all four context-availability cases against the proposal examples.
    def test_fallbacks(self):
        for n,r,expected in [(.85,.75,.705),(.85,None,.675),(None,.75,.63),(None,None,.6)]: self.assertAlmostEqual(blend(.6,n,r),expected,delta=1e-14)

    # Check rejected targets and both flow pair-generation scopes across the dataset.
    def test_invalid_and_flow(self):
        p=self.p
        for args in [('APP01','bad','APP01-FLOW01-S01'),('APP01','APP01-FLOW01-S01','APP02-FLOW01-S01'),('APP01','APP01-FLOW01-S01','APP01-FLOW01-S01')]:
            with self.assertRaises(ValueError): p.pair(*args)
        for fid,f in p.flows.items():
            app=f['app_id']; all_pairs=p.flow(app,fid,'all'); consecutive=p.flow(app,fid,'consecutive')
            all_keys={(r['screen_a'],r['screen_b']) for r in all_pairs['pairs']}
            self.assertEqual(all_keys,set(itertools.combinations(sorted(all_pairs['ordered_screens']),2)))
            self.assertEqual({(r['screen_a'],r['screen_b']) for r in consecutive['pairs']},{key(a,b) for a,b in p.edges[fid]})
            self.assertEqual(len(all_keys),len(all_pairs['pairs']))

if __name__=='__main__': unittest.main()
