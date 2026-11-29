import argparse
import csv
import json
import sys
from pathlib import Path
try:
    from .pipeline import Pipeline, DEFAULT_DATA, DEFAULT_RESULTS
except ImportError as e:
    print(json.dumps({'status':'error','code':'MISSING_DEPENDENCY','message':str(e)}), file=sys.stderr)
    raise SystemExit(2) from e


# Parse pair/flow arguments, call the pipeline, and export new JSON and CSV reports.
def main():
    # Select pair or flow analysis and optional dataset, output, and extraction settings.
    parser = argparse.ArgumentParser(description='Traditional and original weighted G3 analysis')
    parser.add_argument('--data', type=Path, default=DEFAULT_DATA)
    parser.add_argument('--results', type=Path, default=DEFAULT_RESULTS)
    parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parents[2] / 'outputs')
    parser.add_argument('--dataset-root', type=Path, help='Root of a new Excel dataset')
    parser.add_argument('--workbook', type=Path, help='New dataset XLSX workbook')
    parser.add_argument('--screenshots', type=Path, help='Screenshot root; defaults to dataset-root/screenshots or dataset-root')
    parser.add_argument('--fresh', action='store_true', help='Extract features from screenshots instead of using saved scores')
    sub = parser.add_subparsers(dest='mode', required=True)
    pair = sub.add_parser('pair'); pair.add_argument('--app', required=True); pair.add_argument('--screen-a', required=True); pair.add_argument('--screen-b', required=True)
    flow = sub.add_parser('flow'); flow.add_argument('--app', required=True); flow.add_argument('--flow', required=True); flow.add_argument('--scope', required=True, choices=['all','consecutive'])
    args = parser.parse_args()
    try:
        print('Validating dataset provenance and loading metadata...', file=sys.stderr)
        # New datasets use their own validated metadata and never read research score caches.
        if args.dataset_root or args.workbook or args.screenshots:
            from .new_dataset import ExcelPipeline, InputError, export_analysis
            if not args.dataset_root or not args.workbook: raise InputError('MISSING_ARGUMENT', '--dataset-root and --workbook are both required')
            p = ExcelPipeline(args.dataset_root,args.workbook,args.app,args.screenshots)
            result = p.pair(args.app,args.screen_a,args.screen_b) if args.mode == 'pair' else p.flow(args.app,args.flow,args.scope)
            out = export_analysis(p,result,args.output)
            print(f'Wrote new dataset analysis to {out}',file=sys.stderr)
            return
        # Pipeline construction validates inputs before either analysis is run.
        p = Pipeline(args.data, args.results, fresh=args.fresh)
        result = p.pair(args.app,args.screen_a,args.screen_b) if args.mode == 'pair' else p.flow(args.app,args.flow,args.scope)
        out = args.output.resolve(); out.mkdir(parents=True, exist_ok=True)
        stem = f'{args.app}_{args.screen_a}_{args.screen_b}' if args.mode == 'pair' else f'{args.app}_{args.flow}_{args.scope}'
        # Exclusive creation ensures research artifacts and previous results are never overwritten.
        json_path = out / (stem+'.json'); csv_path = out / (stem+'.csv')
        if json_path.exists() or csv_path.exists(): raise FileExistsError('Output exists; choose a new --output directory')
        # JSON preserves evidence; CSV provides a compact review table sorted by G3.
        rows = [result] if args.mode == 'pair' else result['pairs']
        with json_path.open('x',encoding='utf-8') as f: json.dump(result,f,indent=2,ensure_ascii=False,allow_nan=False); f.write('\n')
        with csv_path.open('x',encoding='utf-8',newline='') as f:
            w = csv.DictWriter(f,fieldnames=['application_id','screen_a','screen_b','color','density','layout','traditional','navigation','role','navigation_available','role_available','weighted_g3','delta_g3_minus_traditional']); w.writeheader()
            for r in sorted(rows,key=lambda x:(x['weighted_g3'],x['screen_a'],x['screen_b'])):
                t=r['traditional']; n=r['context']['navigation']; role=r['context']['role']
                w.writerow(dict(application_id=r['application_id'],screen_a=r['screen_a'],screen_b=r['screen_b'],color=t['color'],density=t['density'],layout=t['layout'],traditional=t['composite'],navigation=n['score'],role=role['score'],navigation_available=n['available'],role_available=role['available'],weighted_g3=r['weighted_g3'],delta_g3_minus_traditional=r['delta_g3_minus_traditional']))
        print(f'Wrote {json_path} and {csv_path}',file=sys.stderr)
    except (ValueError, OSError, ImportError, RuntimeError) as e:
        if args.dataset_root or args.workbook or args.screenshots:
            code = getattr(e, 'code', 'MISSING_DEPENDENCY' if isinstance(e, ImportError) else 'INVALID_INPUT' if isinstance(e, ValueError) else 'IO_ERROR')
            parser.exit(2, json.dumps({'status':'error','code':code,'message':str(e)},ensure_ascii=False)+'\n')
        parser.exit(2, f'Error: {e}\n')

if __name__ == '__main__': main()
