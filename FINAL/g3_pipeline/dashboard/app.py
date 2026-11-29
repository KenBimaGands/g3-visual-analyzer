"""G3 Visual Consistency Analyzer: a traceable interface to the verified pipeline."""
import base64
import hashlib
import json
import logging
import shutil
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT/'src'))
from g3_pipeline.new_dataset import ExcelPipeline, InputError
from dashboard_adapter import uploaded_dataset, session_directory, run_analysis, pair_rows, context_label, weight_explanation, low_score, review_row_style
from scoring_guide import show_scoring_guide

st.set_page_config(page_title='G3 Visual Consistency Analyzer',page_icon='◈',layout='wide',initial_sidebar_state='expanded')
font=base64.b64encode(Path(__file__).with_name('assets').joinpath('FunnelSans.ttf').read_bytes()).decode()
st.markdown('<style>@font-face {font-family: Funnel Sans; src: url(data:font/ttf;base64,'+font+') format("truetype"); font-weight: 300 800;}'+Path(__file__).with_name('style.css').read_text()+'</style>',unsafe_allow_html=True)

with st.sidebar:
    st.markdown('<div class="brand"><span class="brand-mark">G3</span> Visual Analyzer</div>',unsafe_allow_html=True)
    st.caption('WORKSPACE')
    page=st.radio('Explore', ['Analyzer', 'How scoring works'],label_visibility='collapsed',key='header_nav')

if page=='How scoring works':
    show_scoring_guide()
    st.stop()

with st.container(key='page_title'):
    st.caption('G3 Visual Analyzer  /  Analyzer')
    st.title('Consistency dashboard')
    st.markdown('<div class="lede">Analyze a flow and review screen pairs that may need attention.</div>',unsafe_allow_html=True)

setup_col, guidance_col = st.columns([2.6, 1], gap='medium')
with guidance_col:
    with st.container(border=True):
        st.markdown('**Getting started**')
        st.caption('1. Validate your dataset')
        st.caption('2. Select and analyze a flow')
        st.caption('3. Review flagged pairs and export')
        with st.expander('Prepare a dataset'):
            st.write('Provide an XLSX with Screens, Navigation, and Flows sheets and the referenced screenshots. An empty Navigation sheet is allowed. ZIP uploads can preserve nested image folders.')
            st.caption('The supported research workbook format can also be used. See the README for exact columns.')

with setup_col, st.container(border=True):
    st.subheader('Provide a dataset')
    source_col, app_col = st.columns(2)
    with source_col: mode=st.radio('Dataset source',(['Existing dataset'] if (PROJECT/'my_application').is_dir() else [])+['Upload dataset'],horizontal=True)
    with app_col: app_id=st.text_input('Application identifier',value='MYAPP',help='Use a unique name such as MYAPP. APP followed by digits is reserved for the research datasets.')
    workbook=None; images=[]; archive=None
    if mode=='Existing dataset':
        dataset_choice=st.selectbox('Dataset',['my_application · Stage 2'])
        dataset=PROJECT/'my_application'
        book=dataset/'App_01_Mobile UI Dataset — Screens & Navigation.xlsx'
        signature=(mode,app_id,str(book))
        st.caption('Validate the supplied workbook to read its current files and metadata.')
    else:
        upload_mode=st.radio('Upload format',['Excel + images','ZIP archive'],horizontal=True)
        if upload_mode=='Excel + images':
            workbook=st.file_uploader('Excel metadata (.xlsx)',type=['xlsx'])
            images=st.file_uploader('Screenshots',type=['png','jpg','jpeg','webp','bmp','tif','tiff'],accept_multiple_files=True)
            st.caption('Individual uploads use their filenames inside screenshots/. Use ZIP to retain folders referenced by the workbook.')
        else:
            archive=st.file_uploader('ZIP with one workbook and screenshots',type=['zip'])
            st.caption('Keep the workbook and screenshot folder together. ZIP contents are checked before extraction.')
        fingerprint=hashlib.sha256()
        for item in [workbook,*images,archive]:
            if item is not None: fingerprint.update(item.name.encode()); fingerprint.update(item.getvalue())
        signature=(mode,app_id,upload_mode,fingerprint.hexdigest())

    if st.session_state.get('signature') not in (None,signature):
        st.session_state.pop('pipeline',None); st.session_state.pop('analysis',None)
        old=st.session_state.pop('upload_dir',None)
        if old: shutil.rmtree(old,ignore_errors=True)
        st.session_state.pop('signature',None)

    if mode=='Upload dataset' and st.session_state.get('upload_dir'):
        if st.button('Clear uploaded data'):
            shutil.rmtree(st.session_state.pop('upload_dir'),ignore_errors=True)
            st.session_state.pop('pipeline',None); st.session_state.pop('analysis',None); st.session_state.pop('signature',None)
            st.rerun()

    if st.button('Validate dataset',type='primary'):
        st.session_state.pop('pipeline',None); st.session_state.pop('analysis',None)
        old=st.session_state.pop('upload_dir',None)
        if old: shutil.rmtree(old,ignore_errors=True)
        root=None
        try:
            with st.spinner('Validating metadata and screenshots…'):
                if mode=='Existing dataset': p=ExcelPipeline(dataset,book,app_id)
                else:
                    root=session_directory()
                    p=uploaded_dataset(root,app_id,workbook=(workbook.name,workbook.getvalue()) if workbook else None,images=[(i.name,i.getvalue()) for i in images],archive=archive.getvalue() if archive else None)
            st.session_state['pipeline']=p; st.session_state['signature']=signature
            if root: st.session_state['upload_dir']=str(root)
        except (InputError,ValueError,OSError,ImportError) as e:
            if root: shutil.rmtree(root,ignore_errors=True)
            st.error(f"{getattr(e,'code','VALIDATION_ERROR')}: {e}")
        except Exception:
            if root: shutil.rmtree(root,ignore_errors=True)
            logging.exception('Unexpected dataset validation error')
            st.error('Validation could not be completed. Check the workbook and screenshot files and try again.')

p=st.session_state.get('pipeline')
if not p:
    st.info('Validate a dataset to preview its flows and begin analysis.')
    st.stop()

st.divider()
st.subheader('Dataset validated')
st.info(f'{p.app} is ready for analysis. Screens with identical image bytes remain separate screen IDs.')
m=st.columns(4)
for col,label,value in zip(m,['Screenshots','Flows','Navigation edges','Application pairs'],[len(p.screens),len(p.flows),len(p.navigation),len(p.screens)*(len(p.screens)-1)//2]): col.metric(label,value)
st.caption('Level-1 roles: '+', '.join(sorted({r or 'Unknown' for r in p.roles.values()})))
with st.expander(f'Metadata notes and warnings ({len(p.provenance_warnings)})'):
    if mode=='Existing dataset': st.caption('For this dataset, the owner confirmed the byte-identical screenshots are distinct screens.')
    if p.provenance_warnings:
        for warning in p.provenance_warnings: st.warning(warning)
    else: st.write('No metadata warnings were reported.')
    if any(not n.get('navigation_evidence') and not n.get('notes') for n in p.navigation): st.info('Some navigation records have no evidence or notes in the imported data.')
    statuses=sorted({str(f.get('verification_status')) for f in p.flows.values() if f.get('verification_status')})
    if statuses: st.write('Flow verification status: '+', '.join(statuses))

st.divider()
st.subheader('Select a flow')
if not p.flows:
    st.info('No flows are available in this dataset.'); st.stop()
flow_col, scope_col = st.columns(2)
with flow_col: flow=st.selectbox('User flow',list(p.flows),format_func=lambda f:f"{p.flows[f].get('flow_name') or f} · {f}" if p.flows[f].get('flow_name') else f)
with scope_col: scope_label=st.radio('Pairs to analyze',['All within-flow pairs','Documented consecutive transitions only'],horizontal=True)
scope='all' if scope_label=='All within-flow pairs' else 'consecutive'
ids=p.orders[flow]; edges=sorted(p.edges[flow]); expected=len(ids)*(len(ids)-1)//2 if scope=='all' else len({tuple(sorted(e)) for e in edges})
st.caption(f'{len(ids)} screens · {len(edges)} documented within-flow transitions · {expected} target pairs. Context searches the entire application.')
if p.flows[flow].get('verification_status'): st.warning('Flow verification status: '+str(p.flows[flow]['verification_status']))
else: st.caption('Flow-level verification status: not recorded in this workbook.')
if any('screen sequence uses workbook row order' in w and w.startswith(flow+':') for w in p.provenance_warnings): st.info('Screens shown in workbook row order; this is not a verified navigation sequence.')
with st.expander('Flow screens and navigation'):
    for start in range(0,len(ids),4):
        cols=st.columns(4)
        for col,sid in zip(cols,ids[start:start+4]):
            with col:
                st.image(str(p.data/p.screens[sid]['image_path']),width='stretch')
                st.caption(f"{sid}  ·  {p.roles[sid] or 'Unknown role'}")
    if edges:
        st.markdown('**Documented transitions**')
        for a,b in edges: st.caption(f'{a} → {b}')
    else: st.caption('No documented transitions in this flow.')

if st.button('Analyze flow',type='primary',disabled=expected==0):
    st.session_state.pop('analysis',None)
    try:
        with st.spinner('Analyzing screens and generating reports. This may take a few minutes…'):
            result,files=run_analysis(p,flow,scope)
        st.session_state['analysis']=(flow,scope,result,files)
    except (InputError,ValueError,OSError,ImportError,RuntimeError) as e:
        st.error(f"{getattr(e,'code','ANALYSIS_ERROR')}: {e}")
    except Exception:
        logging.exception('Unexpected analysis error')
        st.error('Analysis could not be completed. Check the dataset and try again.')

analysis=st.session_state.get('analysis')
if not analysis or analysis[:2]!=(flow,scope):
    st.info('Choose a flow and select Analyze flow to build the review queue.' if expected else 'No pairs are available for the selected scope.')
    st.stop()
_,_,result,files=analysis; pairs=result['pairs']

st.divider()
st.subheader('Flow overview')
st.caption(f'{p.app}  /  {flow} · {len(pairs)} pairs analyzed')
rows=pair_rows(pairs,p.screens)
flag_fields=('color_warning','density_warning','layout_warning','traditional_warning','navigation_warning','role_warning','g3_warning')
counts=[len(pairs),sum(any(row[name] for name in flag_fields) for row in rows),sum(r['context']['navigation']['available'] for r in pairs),sum(r['context']['role']['available'] for r in pairs),sum(r['context']['navigation']['available'] and r['context']['role']['available'] for r in pairs),sum(not (r['context']['navigation']['available'] and r['context']['role']['available']) for r in pairs),sum(not r['context']['navigation']['available'] and not r['context']['role']['available'] for r in pairs),sum(abs(r['delta_g3_minus_traditional'])>1e-12 for r in pairs)]
labels=['Pairs analyzed','Pairs with low scores','Navigation available','Role available','Both available','Any fallback','Traditional only','G3 changed']
cols=st.columns(4)
for col,label,value in zip(cols,labels[:4],counts[:4]): col.metric(label,value)
with st.expander('More context details'):
    cols=st.columns(4)
    for col,label,value in zip(cols,labels[4:],counts[4:]): col.metric(label,value)
st.markdown('### Review queue')
st.caption('Red identifies a pair and its low scores; the flow is highlighted only on those pair rows. Scores below 0.50 are flagged for review. This illustrative threshold is not validated; unavailable scores are not flagged.')
table=pd.DataFrame(rows)
st.button('Find pairs low in both methods', on_click=st.session_state.__setitem__, args=('review_warning_filter','Both warnings'))
with st.expander('Review filters', expanded=False):
    filter_columns=st.columns(2)
    with filter_columns[0]:
        context=st.selectbox('Context availability',['All','Both','Navigation only','Role only','Traditional fallback'])
        selected_role=st.selectbox('Functional role',['All']+sorted({str(p.screens[s]['role_l1']) for s in ids}))
    with filter_columns[1]:
        sort=st.selectbox('Sort by',['Weighted G3','Traditional','Color','Density','Layout','Difference'])
        warning_filter=st.selectbox('Review warnings',['All pairs','Low traditional','Low G3','Either warning','Both warnings'],key='review_warning_filter')
    if warning_filter=='Low traditional': table=table[table['traditional_warning']!='']
    elif warning_filter=='Low G3': table=table[table['g3_warning']!='']
    elif warning_filter=='Either warning': table=table[(table['traditional_warning']!='') | (table['g3_warning']!='')]
    elif warning_filter=='Both warnings': table=table[(table['traditional_warning']!='') & (table['g3_warning']!='')]
    range_columns=st.columns(3)
    with range_columns[0]: g3_range=st.slider('Weighted G3 range',0.0,1.0,(0.0,1.0),.01)
    with range_columns[1]: traditional_range=st.slider('Traditional range',0.0,1.0,(0.0,1.0),.01)
    with range_columns[2]: difference_range=st.slider('Difference range',-1.0,1.0,(-1.0,1.0),.01)
if context!='All': table=table[table['context']==context]
if selected_role!='All': table=table[(table['role_a']==selected_role)|(table['role_b']==selected_role)]
table=table[table['weighted_g3'].between(*g3_range)&table['traditional'].between(*traditional_range)&table['difference'].between(*difference_range)]
st.caption(f'Warning filter: {warning_filter} · Context: {context} · Role: {selected_role} · Sorted by: {sort}')
table=table.sort_values({'Weighted G3':'weighted_g3','Traditional':'traditional','Color':'color','Density':'density','Layout':'layout','Difference':'difference'}[sort],kind='stable')
show_first=st.checkbox('Show only the first pairs in this ranking')
if show_first and not table.empty:
    limit=st.number_input('Number of pairs to show',min_value=1,max_value=len(table),value=min(5,len(table)),step=1)
    table=table.head(limit)
table=table.reset_index(drop=True)
table.index=table.index+1
table.index.name='Review order'
flagged_count=sum(any(row[name] for name in flag_fields) for row in table.to_dict('records'))
if flagged_count: st.warning(f'{flagged_count} of {len(table)} displayed pairs have at least one low score. Select a pair to review its details.')
display_columns=['flow','screen_a','screen_b','traditional','weighted_g3','low_scores','color','density','layout','navigation','role','context']
st.dataframe(table.style.apply(review_row_style,axis=1).format({k:'{:.4f}' for k in ['color','density','layout','traditional','navigation','role','weighted_g3']},na_rep='—'),column_order=display_columns,column_config={'flow':'Flow','screen_a':'Screen A','screen_b':'Screen B','traditional':'Traditional','weighted_g3':'Weighted G3','low_scores':'Low scores','color':'Color','density':'Density','layout':'Layout','navigation':'Navigation','role':'Role','context':'Context'},hide_index=False,width='stretch')
if table.empty:
    st.info('No pairs match these filters. Adjust the filters to inspect a pair.')
else:
    lookup={(r['screen_a'],r['screen_b']):r for r in pairs}
    options=[(r.screen_a,r.screen_b) for r in table.itertuples()]
    selected=st.selectbox('Inspect a pair',options,format_func=lambda t:f'{t[0]}  ↔  {t[1]}')
    pair=lookup[selected]; st.markdown('### Pair detail')
    left,right=st.columns(2)
    for col,sid in zip([left,right],selected):
        with col:
            st.image(str(p.data/p.screens[sid]['image_path']),width='stretch')
            st.markdown(f'**{sid}**'); st.caption(f"Flow: {p.screens[sid]['flow_id']} · Level-1 role: {p.roles[sid] or 'Unknown'}")
    st.markdown('**Traditional similarity**')
    st.caption('Color compares palettes; density compares foreground and edges; layout compares occupied grid cells.')
    st.caption('Scores range from 0 to 1. ⚠ Low marks scores below 0.50 for review; this illustrative cutoff is not validated.')
    cols=st.columns(4)
    for col,k in zip(cols,['color','density','layout','composite']):
        value=pair['traditional'][k]; col.metric(k.title(),f'{value:.4f}')
    low_traditional=[('traditional' if k=='composite' else k) for k in ['color','density','layout','composite'] if low_score(pair['traditional'][k])]
    for start in range(0,len(low_traditional),2):
        for col,label in zip(st.columns(2),low_traditional[start:start+2]): col.warning(f'Low {label} score')
    n=pair['context']['navigation']; r=pair['context']['role']
    st.markdown('**Weighted G3**'); st.write(weight_explanation(pair))
    st.caption('Context scores compare other screens with the same role or navigation position; they are not direct similarity scores for this pair and may raise or lower G3.')
    cols=st.columns(5)
    for col,label,value in zip(cols,['Traditional','Navigation','Role','Weighted G3','G3 − Traditional'],[pair['traditional']['composite'],n['score'],r['score'],pair['weighted_g3'],pair['delta_g3_minus_traditional']]):
        col.metric(label,'Unavailable' if value is None else f'{value:.4f}')
    low_context=[label for label,value in [('Traditional',pair['traditional']['composite']),('Navigation',n['score']),('Role',r['score']),('Weighted G3',pair['weighted_g3'])] if low_score(value)]
    for start in range(0,len(low_context),2):
        for col,label in zip(st.columns(2),low_context[start:start+2]): col.warning(f'Low {label} score')
    for title,ctx in [('Navigation evidence',n),('Functional role evidence',r)]:
        with st.expander(f"{title} · {'available' if ctx['available'] else 'unavailable'}"):
            if ctx['references']: st.dataframe(pd.DataFrame(ctx['references']),hide_index=True,width='stretch')
            else:
                st.write('No eligible reference comparisons. This context weight returns to Traditional.')
                if title=='Navigation evidence': st.caption('Navigation requires two distinct predecessors or two distinct successors with the same known role. A direct link between the selected screens alone is not enough.')
    if pair['warnings']:
        with st.expander('Pair warnings'):
            for warning in pair['warnings']: st.write(warning)

st.divider()
st.subheader('Export results')
st.caption('Downloads contain full-precision backend values. The review queue CSV is ordered by G3 across the full flow; on-screen filters and sort choices do not change it. JSON includes input provenance and scoring settings.')
exports=[('Full analysis JSON','flow_analysis.json','application/json'),('Pairwise results CSV','g3_pairwise_scores.csv','text/csv'),('Review queue CSV','review_queue.csv','text/csv'),('Dataset validation','dataset_validation.json','application/json'),('Context reference evidence','context_evidence.json','application/json')]
for start in range(0,len(exports),3):
    cols=st.columns(3)
    for col,(label,name,mime) in zip(cols,exports[start:start+3]): col.download_button(label,files[name],file_name=name,mime=mime,width='stretch')
