"""User-facing explanation of the dashboard's existing scoring pipeline."""
import streamlit as st


def show_scoring_guide():
    with st.container(key='page_title'):
        st.caption('Guide  /  The analysis')
        st.title('How scoring works')
        st.markdown('Follow a screenshot from upload to the final review queue. The analyzer compares measurable visual features and then adds available application context.')
    main_col, summary_col = st.columns([2.6, 1], gap='medium')
    with summary_col, st.container(border=True):
        st.markdown('**At a glance**')
        st.caption('Traditional: color, density and layout in equal parts.')
        st.caption('G3: 50% Traditional, 30% navigation and 20% role when both contexts are available.')
        st.caption('Missing context weight returns to Traditional.')
        st.caption('A score below 0.50 is flagged for review; this cutoff is illustrative.')
    with main_col:
        st.info('The result is a pair-level similarity score. A score helps you decide what to inspect; it is not a verdict on the quality of a design.')

        st.subheader('01  /  Provide and validate the dataset')
        st.markdown('Upload an Excel workbook and screenshots, or a ZIP containing both. The analyzer reads each screen ID, flow, level-1 role and directed navigation link. It checks that screens and images exist, IDs are unique, and navigation links point to valid screens. An empty navigation sheet is allowed.')
        st.markdown('Choose a flow and whether to compare **all pairs** of its screens or **documented consecutive transitions**. The selected flow defines the pairs being reviewed; context references can come from anywhere in the same application.')

        st.subheader('02  /  Prepare each screenshot')
        st.markdown('The image is oriented using its EXIF metadata, transparent pixels are placed on white, and the image is resized to a maximum side of 512 pixels without stretching or enlarging it. A background estimate and foreground mask are built; the pipeline can correct a large smooth background gradient when its conditions are met.')
        st.markdown('From each prepared screenshot, the analyzer extracts:')
        st.markdown('''- **Color:** up to five dominant colors and the proportion of the image each represents.
- **Density:** foreground coverage and the proportion of pixels detected as edges.
- **Layout:** foreground components are enclosed in bounding boxes, then represented as occupancy across a 4-column × 8-row grid.''')

        st.subheader('03  /  Calculate Traditional similarity')
        st.markdown('For each selected pair, the analyzer compares the screenshots on three visual dimensions. Each produces a score from 0 to 1; a higher score means the measured features are more alike.')
        st.markdown('''- **Color:** compares the two weighted palettes using perceptual color distance and earth mover’s distance; larger differences reduce the score.
- **Density:** averages similarity of foreground coverage and similarity of edge density.
- **Layout:** compares occupancy in corresponding grid cells; larger average differences reduce the score.''')
        st.code('Traditional = (Color + Density + Layout) / 3', language=None)
        st.caption('Each dimension contributes equally. Density itself gives foreground and edge similarity equal weight.')

        st.subheader('04  /  Find navigation and role context')
        st.markdown('**Navigation context** compares the immediate neighbors of the two screens: predecessor with predecessor, or successor with successor. A reference comparison is eligible only when the two neighbors are distinct and have the same known level-1 role. The navigation score is the average Traditional similarity of eligible neighbor pairs. A direct link between the selected screens alone does not guarantee an eligible comparison.')
        st.markdown('**Role context** looks across the application for other screens with the same known level-1 role as each selected screen. It compares each endpoint to its eligible same-role references, excluding the two selected screens; the score averages the available endpoint means. Level-2 roles are not used.')
        st.caption('A context is unavailable when no eligible reference comparisons exist. This does not necessarily mean that navigation records or role metadata are missing.')

        st.subheader('05  /  Calculate weighted G3')
        st.markdown('When both contexts are available, the existing method combines direct visual similarity with the two context scores:')
        st.code('G3 = 0.50 × Traditional + 0.30 × Navigation + 0.20 × Role', language=None)
        st.markdown('When a context is unavailable, its weight returns to Traditional:')
        st.markdown('''- Navigation only: **0.70 × Traditional + 0.30 × Navigation**
- Role only: **0.80 × Traditional + 0.20 × Role**
- Neither available: **G3 = Traditional**''')
        st.caption('Context scores compare reference screens, not the selected images directly, so they can raise or lower G3 relative to Traditional.')

        st.subheader('06  /  Review and export')
        st.markdown('The review queue sorts pairs by score and lets you filter by context, role, warning and score. Inspect the two screenshots, their individual visual scores and context evidence together. A warning marks each available score below 0.50 for review; the cutoff is illustrative and is not a validated judgment of inconsistency.')
        st.markdown('Export the full-precision scores, the full flow review queue, validation report and context evidence. The review queue download covers the full selected flow and is not limited by the on-screen filters. No overall flow score is calculated.')
