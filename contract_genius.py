import re
from datetime import datetime, timezone
from uuid import uuid4
from io import BytesIO

import streamlit as st
from docx import Document
from PIL import Image, ImageOps
from pypdf import PdfReader
import pytesseract
from pytesseract import TesseractNotFoundError

st.set_page_config(page_title='Contract Genius', page_icon='🛡️', layout='wide')
st.markdown('''<style>.block-container{max-width:1050px;padding-top:2rem}div.stButton>button[kind="primary"]{background:#17365d;border-color:#17365d}h1,h2,h3{color:#183252}</style>''', unsafe_allow_html=True)

for key, value in {'page':'login','analysis':None,'scan_current':[],'scan_competitor':[], 'history':[], 'demo_email':'', 'report_id':None}.items():
    if key not in st.session_state:
        st.session_state[key] = value


def read_doc(upload):
    d = Document(BytesIO(upload.getvalue()))
    lines = [p.text.strip() for p in d.paragraphs if p.text.strip()]
    for t in d.tables:
        for row in t.rows:
            lines.append(' | '.join(c.text.strip() for c in row.cells))
    return '\n'.join(lines)


def read_pdf(upload):
    reader = PdfReader(BytesIO(upload.getvalue()))
    return '\n'.join(page.extract_text() or '' for page in reader.pages)


def read_image(upload):
    image = Image.open(BytesIO(upload.getvalue()))
    image = ImageOps.exif_transpose(image).convert('RGB')
    try:
        return pytesseract.image_to_string(image, config='--psm 3')
    except TesseractNotFoundError:
        raise RuntimeError('Tesseract OCR is not installed on the computer running this app. Install the Tesseract program, then restart Streamlit.')


def sections(text):
    chunks = re.split(r'(?m)^\s*(?=\d{1,2}\.\s+)', text)
    result = {}
    for chunk in chunks:
        m = re.match(r'\s*(\d{1,2})\.\s+([^\n]+)', chunk)
        if m:
            result[int(m.group(1))] = (m.group(2), chunk.strip())
    return result


def extract(text):
    s = sections(text)
    def clause(n):
        return s.get(n, ('Not found', ''))[1]
    def money(t):
        m = re.search(r'\$\s*([\d,]+)', t)
        return int(m.group(1).replace(',', '')) if m else None
    def duration(t):
        m = re.search(r'(\d+)\s*[- ]?months?', t, re.I)
        if m: return int(m.group(1))
        m = re.search(r'(\d+)\s*[- ]?years?', t, re.I)
        return int(m.group(1)) * 12 if m else None
    header = text[:500].upper()
    vendor = 'Sentinel Ridge' if 'SENTINEL RIDGE' in header else 'Aegis Harbor' if 'AEGIS HARBOR' in header else 'Unknown vendor'
    return {'name':vendor, 'text':text, 'sections':s, 'fee':money(clause(3)),
            'months':duration(clause(2)), 'license':clause(4),
            'renewal':clause(5), 'sla':clause(6), 'incident':clause(7),
            'data':clause(8), 'audit':clause(9), 'termination':clause(10),
            'deployment':clause(11), 'privacy':clause(12), 'insurance':clause(13)}


def detail(label, a, b, key, interpretation):
    with st.expander(label):
        c1, c2 = st.columns(2)
        with c1:
            st.markdown('**Current — ' + a['name'] + '**')
            st.write(a[key] if a[key] else 'Not found in extracted text')
        with c2:
            st.markdown('**Competitor — ' + b['name'] + '**')
            st.write(b[key] if b[key] else 'Not found in extracted text')
        st.info(interpretation)


def contract_input(label, slug):
    st.markdown(f'#### {label}')
    mode = st.radio('Choose input method', ['Upload DOCX / PDF', 'Scan with camera', 'Upload page photos'],
                    horizontal=True, key=f'mode_{slug}')
    if mode == 'Upload DOCX / PDF':
        upload = st.file_uploader('Choose a Word or PDF contract', type=['docx', 'pdf'], key=f'doc_{slug}')
        if upload is None:
            return None
        try:
            if upload.name.lower().endswith('.docx'):
                return read_doc(upload)
            return read_pdf(upload)
        except Exception as exc:
            st.error(f'Could not read this document: {exc}')
            return None

    if mode == 'Scan with camera':
        st.caption('On your phone, photograph one page at a time. Tap Add page after each photo, then take the next one.')
        shot = st.camera_input('Photograph a contract page', key=f'camera_{slug}')
        if shot is not None:
            signature = (shot.name, shot.size, hash(shot.getvalue()))
            if st.button('Add photographed page', key=f'add_{slug}', type='primary'):
                try:
                    page_text = read_image(shot)
                    if not page_text.strip():
                        st.warning('No readable text found. Retake this page with better lighting.')
                    elif any(item['signature'] == signature for item in st.session_state[f'scan_{slug}']):
                        st.info('This photo has already been added.')
                    else:
                        st.session_state[f'scan_{slug}'].append({'signature':signature, 'text':page_text})
                        st.success('Page added. You can photograph the next page.')
                except Exception as exc:
                    st.error(f'Could not scan the photo: {exc}')
        pages = st.session_state[f'scan_{slug}']
        st.write(f'Pages added: {len(pages)}')
        if pages and st.button('Clear scanned pages', key=f'clear_{slug}'):
            st.session_state[f'scan_{slug}'] = []
            st.rerun()
        if pages:
            text = '\n\n'.join(p['text'] for p in pages)
            return st.text_area('Review and correct scanned text before comparing', value=text,
                                height=180, key=f'correct_{slug}')
        return None

    images = st.file_uploader('Choose photos of contract pages (in page order)',
                              type=['jpg', 'jpeg', 'png'], accept_multiple_files=True,
                              key=f'photos_{slug}')
    if not images:
        return None
    try:
        extracted = '\n\n'.join(read_image(photo) for photo in images)
        if not extracted.strip():
            st.warning('No readable text found in these photos.')
            return None
        return st.text_area('Review and correct extracted text', value=extracted,
                            height=180, key=f'photo_text_{slug}')
    except Exception as exc:
        st.error(f'Could not read these photos: {exc}')
        return None


if st.session_state.page == 'login':
    st.title('🛡️ Contract Genius')
    st.caption('Enterprise Contract Intelligence · Classroom MVP')
    st.subheader('Sign in')
    with st.form('login'):
        email = st.text_input('Email address', placeholder='demo@contractgenius.local')
        password = st.text_input('Password', type='password')
        submit = st.form_submit_button('Sign In', type='primary', use_container_width=True)
    st.caption('Demo only: enter any nonempty email and password. This is not secure authentication.')
    if submit:
        if email.strip() and password:
            st.session_state.demo_email = email.strip()
            st.session_state.page = 'dashboard'
            st.rerun()
        else:
            st.warning('Enter a demo email and password.')

elif st.session_state.page in ('dashboard', 'new'):
    left, right = st.columns([5, 1])
    with left: st.title('🛡️ Contract Genius')
    with right:
        if st.button('Sign out'):
            # Clear all session data, including uploaded/scanned text and history.
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()
    st.caption('Compare vendor contracts · Verify original clauses · Prepare negotiations')
    nav1, nav2 = st.columns(2)
    with nav1:
        if st.button('Dashboard / History', use_container_width=True):
            st.session_state.page = 'dashboard'
            st.rerun()
    with nav2:
        if st.button('+ New Comparison', type='primary', use_container_width=True):
            st.session_state.page = 'new'
            st.session_state.analysis = None
            st.session_state.report_id = None
            for key in list(st.session_state.keys()):
                if key.startswith(('mode_', 'doc_', 'camera_', 'photos_', 'correct_', 'photo_text_')):
                    del st.session_state[key]
            st.session_state.scan_current = []
            st.session_state.scan_competitor = []
            st.rerun()
    if st.session_state.page == 'dashboard':
        st.subheader('Your comparison dashboard')
        st.caption(f'Signed in as {st.session_state.demo_email} (demo session)')
        st.info('History is available only in this browser session. Signing out, disconnecting or restarting the app may erase it. Use fictional contracts only.')
        history = st.session_state.history
        c1, c2, c3 = st.columns(3)
        c1.metric('Completed comparisons', len(history))
        c2.metric('Contract reviews', len(history) * 2)
        c3.metric('Comparisons with lower competitor base fee', sum(1 for h in history if h['a']['fee'] is not None and h['b']['fee'] is not None and h['a']['fee'] > h['b']['fee']))
        st.subheader('Comparison history')
        search = st.text_input('Search by vendor or date', key='history_search').strip().lower()
        if not history:
            st.info('No comparisons yet. Select New Comparison to get started.')
        matches = [h for h in reversed(history) if search in (h['a']['name'] + ' ' + h['b']['name'] + ' ' + h['date']).lower()]
        if history and not matches:
            st.info('No matching comparisons.')
        for h in matches:
            a, b = h['a'], h['b']
            diff = a['fee'] - b['fee'] if a['fee'] is not None and b['fee'] is not None else None
            with st.container(border=True):
                st.write(f"**{a['name']} vs. {b['name']}**")
                st.caption(h['date'])
                st.write(f'Annual base fee difference: ${diff:,.0f}' if diff is not None else 'Annual base fee difference: Unknown')
                st.caption('Base fee difference only; not verified net savings.')
                st.write('Negotiation topics: pricing, licensing flexibility, exit and renewal terms.')
                if not a['sections'] or not b['sections']:
                    st.warning('Numbered clauses were not recognized in one or both contracts.')
                x, y = st.columns(2)
                with x:
                    if st.button('View Report', key='view_' + h['id'], use_container_width=True):
                        st.session_state.analysis = (a, b)
                        st.session_state.report_id = h['id']
                        st.session_state.page = 'report'
                        st.rerun()
                with y:
                    if st.button('Delete comparison', key='delete_' + h['id'], use_container_width=True):
                        st.session_state.history = [item for item in history if item['id'] != h['id']]
                        if st.session_state.report_id == h['id']:
                            st.session_state.analysis = None
                            st.session_state.report_id = None
                        st.rerun()
        st.stop()
    st.subheader('New contract comparison')
    a_text = contract_input('Current vendor agreement', 'current')
    st.divider()
    b_text = contract_input('Competitor agreement', 'competitor')
    if st.button('Compare Contracts', type='primary', use_container_width=True):
        if not a_text or not a_text.strip() or not b_text or not b_text.strip():
            st.warning('Provide readable text for both contracts to continue.')
        else:
            a, b = extract(a_text), extract(b_text)
            st.session_state.analysis = (a, b)
            record_id = uuid4().hex
            st.session_state.report_id = record_id
            st.session_state.history.append({'id': record_id, 'date': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'), 'a': a, 'b': b})
            if not a['sections'] or not b['sections']:
                st.warning('Comparison prepared, but numbered clauses were not recognized in one or both documents. Review the report carefully.')
            else:
                st.success('Comparison prepared. Open the report below.')
    if st.session_state.analysis:
        a, b = st.session_state.analysis
        st.markdown(f'**Ready:** {a["name"]} vs. {b["name"]}')
        if st.button('View Analysis →', type='primary', use_container_width=True):
            st.session_state.page = 'report'
            st.rerun()
    st.caption('Only fictional classroom documents should be uploaded. Camera images are processed by OCR on the computer hosting Streamlit. Analysis is rule-based and must be checked against source clauses.')

else:
    a, b = st.session_state.analysis or (None, None)
    if a is None:
        st.session_state.page = 'dashboard'
        st.rerun()
    if st.button('← Back to dashboard'):
        st.session_state.page = 'dashboard'
        st.rerun()
    st.title('Contract Comparison Report')
    st.caption(f'{a["name"]} (current) vs. {b["name"]} (competitor)')
    if a['name'] == 'Aegis Harbor' and b['name'] == 'Sentinel Ridge':
        st.warning('These sample contracts appear to be uploaded in reverse order. Go back and switch them for the intended comparison.')
    if 'Unknown vendor' in (a['name'], b['name']):
        st.warning('One vendor could not be identified from the header. Review the extracted clauses carefully.')
    fee_a, fee_b = a['fee'], b['fee']
    diff = fee_a - fee_b if fee_a is not None and fee_b is not None else None
    c1, c2, c3 = st.columns(3)
    c1.metric('Current annual base', f'${fee_a:,.0f}' if fee_a is not None else 'Unknown')
    c2.metric('Competitor annual base', f'${fee_b:,.0f}' if fee_b is not None else 'Unknown')
    c3.metric('Annual base difference', f'${diff:,.0f}' if diff is not None else 'Unknown')
    if diff is not None:
        st.caption(f'Two-year base subscription difference: ${diff * 2:,.0f}. Not a verified net saving; excludes migration, add-ons, penalties and usage.')
    st.subheader('Side-by-side findings')
    st.dataframe([
        {'Category':'Annual base fee','Current':f'${fee_a:,.0f}' if fee_a is not None else 'Unknown','Competitor':f'${fee_b:,.0f}' if fee_b is not None else 'Unknown'},
        {'Category':'Initial term','Current':f'{a["months"]} months' if a['months'] else 'Unknown','Competitor':f'{b["months"]} months' if b['months'] else 'Unknown'},
        {'Category':'Licensing','Current':'See §4','Competitor':'See §4'},
        {'Category':'Renewal','Current':'See §5','Competitor':'See §5'},
        {'Category':'Incident response','Current':'See §7','Competitor':'See §7'},
        {'Category':'Termination','Current':'See §10','Competitor':'See §10'},
    ], hide_index=True, use_container_width=True)
    st.subheader('Priority negotiation points')
    if diff is not None and diff > 0:
        st.markdown(f'**1. Subscription pricing:** Competitor base pricing is ${diff:,.0f} lower annually. Request a price match or concession; validate all other costs first.')
    else:
        st.markdown('**1. Pricing:** Review the original annual fee clauses; no positive competitor base-price advantage is confirmed.')
    st.markdown('**2. Licensing flexibility:** Compare annual minimum commitments with monthly changes and any minimum billing floor (§4).')
    st.markdown('**3. Exit and renewal terms:** Compare auto-renewal, notice windows, termination rights, and exit charges (§§5, 10).')
    st.subheader('Clause-by-clause evidence')
    for title, key, n, note in [
        ('Pricing and billing', 'fee', 3, 'Compare annual subscription fees and payment cadence.'),
        ('Licensing flexibility', 'license', 4, 'Monthly adjustments may still be limited by a minimum fee floor.'),
        ('Renewal and price increases', 'renewal', 5, 'Watch for automatic renewal, notice deadlines, and price caps.'),
        ('Service availability', 'sla', 6, 'Compare uptime targets and service credit remedies.'),
        ('Security incidents', 'incident', 7, 'Compare incident notification and critical-ticket response commitments.'),
        ('Data retention and export', 'data', 8, 'Extra retention or migration services can reduce apparent savings.'),
        ('Audit and assurance', 'audit', 9, 'Compare assessment rights and audit costs.'),
        ('Termination and exit', 'termination', 10, 'Legal should review exit fees and any remaining payment obligations.'),
        ('Deployment and training', 'deployment', 11, 'Implementation, integration, and training costs may be excluded.'),
        ('Subprocessor changes', 'privacy', 12, 'Compare advance notice and objection rights.'),
        ('Cyber insurance', 'insurance', 13, 'Insurance limits should be checked against vendor-risk standards.'),
    ]:
        # For fee, display the actual source clause rather than only the parsed numeric amount.
        if key == 'fee':
            with st.expander(f'§{n} — {title}'):
                x, y = st.columns(2)
                with x:
                    st.markdown('**Current — ' + a['name'] + '**')
                    st.write(a['sections'].get(n, ('', 'Not found in extracted text'))[1])
                with y:
                    st.markdown('**Competitor — ' + b['name'] + '**')
                    st.write(b['sections'].get(n, ('', 'Not found in extracted text'))[1])
                st.info(note)
        else:
            detail(f'§{n} — {title}', a, b, key, note)
    st.subheader('Open risks and verification')
    st.warning('Unknown until verified: implementation fees, migration effort, compatibility, total endpoint usage, termination exposure, and final net savings. Legal, IT, and Finance review is required.')
    st.caption('Classroom MVP. OCR and deterministic extraction; not generative AI, legal advice, or an enterprise security system. Confirm every finding against the original agreement.')
