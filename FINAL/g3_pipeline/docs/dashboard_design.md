# Dashboard design reference

The dashboard adapts the [Proto-A-Thon design system](https://www.figma.com/design/nWSuJjJMDTDbrNDNwTCmVr/UI-Design---Proto-A-Thon?node-id=2-4) and its analytics screen (node `455:16448`) to Streamlit. The reference file includes both a component library and several exploratory directions; the analytics screen is the closest match to the dashboard's information-review workflow.

The product screen uses a `#f9f9f9` canvas, white surfaces, thin neutral borders, 12 px panel radii and compact 14 px controls. Navigation groups items inside a bordered capsule and uses blue (`#0077ff`) for the active item. The component library uses 40 px primary buttons with 4 px corners and white outlined inputs with 8 px corners. The dashboard embeds the reference’s Funnel Sans variable font from Google Fonts under the SIL Open Font License; Inter and system sans-serif remain fallbacks.

The dashboard applies those patterns to its own navigation, inputs, metrics and evidence rather than copying the reference application's logistics content. It retains the existing Streamlit controls and backend, including validation, score computation, review warnings, filters and exports. At narrow widths the navigation wraps and Streamlit's columns stack.

The Hi-Fi detail views pair a wide primary workspace with a narrower evidence column. The dataset setup and pair review adapt that relationship to the existing analyzer. The sidebar contains the compact identity and page navigation; each page retains its own title.
