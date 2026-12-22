import json
import math
import os
import random
from datetime import datetime, date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

PORT = int(os.environ.get("PORT", 3000))

SUR = ['王', '李', '張', '陳', '林', '黃', '吳', '劉', '蔡', '楊', '蕭', '游']
GIV = ['冠惟', '美玲', '伯嘉', '雅婷', '俊傑', '怡君', '家豪', '淑芬', '建宏', '佩珊', '承翰', '怡萱', '冠宇', '易鑫']

PAT = 'https://twcore.mohw.gov.tw/ig/twcore/StructureDefinition/Patient-twcore'
OBS = 'https://twcore.mohw.gov.tw/ig/twcore/StructureDefinition/Observation-laboratoryResult-twcore'
MED = 'https://twcore.mohw.gov.tw/ig/twcore/StructureDefinition/MedicationRequest-twcore'
ALG = 'https://twcore.mohw.gov.tw/ig/twcore/StructureDefinition/AllergyIntolerance-twcore'

NS = {
    'a': 'https://example.org/identifier/hospital-a-mrn',
    'b': 'https://example.org/identifier/hospital-b-mrn',
}
BASE = 'http://example.org/fhir/'
V2 = 'http://terminology.hl7.org/CodeSystem/v2-0203'
ATC = 'http://www.whocc.no/atc'

DA = '2026-09-12'
DAMOX = '2026-08-03'
DB = '2026-10-05'

DRUGS = {
    'metformin': ('A10BA02', 'Metformin'),
    'glucophage': ('A10BA02', 'Metformin'),
    'amoxicillin': ('J01CA04', 'Amoxicillin'),
}
ALLERGENS = {
    'penicillin': ('J01C', 'Penicillins'),
}

DB_STATE = {
    'truth': [],
    'rawTextA': '',
    'rawJsonB': [],
    'outA': [],
    'outB': [],
    'logs': [],
    'lastKey': '',
}


def pad2(n: int) -> str:
    return str(n).zfill(2)


def to_a(d: str) -> str:
    return d.replace('-', '/')


def to_b(d: str) -> str:
    y, m, x = d.split('-')
    return f"{x}/{m}/{y}"


def from_b(t: str, fmt: str) -> str:
    a, b, y = t.split('/')
    day = a if fmt == 'dmy' else b
    month = b if fmt == 'dmy' else a
    return f"{y}-{month}-{day}"


def js_round(val: float) -> int:
    return math.floor(val + 0.5)


def gen_patients(n: int, edge: bool) -> list:
    out = []
    id_pad = max(2, len(str(n)))
    mrn_pad = max(5, len(str(n)))

    for i in range(n):
        p = {
            'id': 'P' + str(i + 1).zfill(id_pad),
            'name': random.choice(SUR) + random.choice(GIV),
            'y': random.randint(1940, 2010),
            'm': random.randint(1, 12),
            'd': random.randint(1, 28),
            'gender': random.choice(['male', 'female']),
            'glu': random.randint(70, 260),
        }
        if edge and i == 0:
            p.update({'name': '王小明', 'y': 2000, 'm': 2, 'd': 1, 'gender': 'male'})
        if edge and i > 0 and random.random() < 0.25:
            p['gender'] = 'unknown'

        p['birth'] = f"{p['y']}-{pad2(p['m'])}-{pad2(p['d'])}"
        p['mrnA'] = 'A' + str(i + 1).zfill(mrn_pad)
        p['mrnB'] = 'B' + str(i + 1).zfill(mrn_pad)
        p['c'] = {
            'metA': random.random() < 0.8,
            'amoxA': random.random() < 0.4,
            'metB': random.random() < 0.7,
            'algB': random.random() < 0.4,
            'a1cA': random.randint(55, 110) / 10,
            'a1cB': random.randint(55, 110) / 10,
        }
        if edge and i == 0:
            p['c']['metA'] = True
            p['c']['amoxA'] = True
            p['c']['metB'] = True
            p['c']['algB'] = True
        out.append(p)
    return out


def format_raw_a(p: dict) -> str:
    g_map = {'male': '0', 'female': '1', 'unknown': ''}
    return ','.join([
        p['mrnA'],
        p['name'],
        f"{p['y']}/{pad2(p['m'])}/{pad2(p['d'])}",
        g_map[p['gender']],
        'Glucose',
        str(p['glu']),
        'mg/dL',
    ])


def format_raw_b(p: dict) -> dict:
    g_map = {'male': 'm', 'female': 'f', 'unknown': 'x'}
    return {
        'Chart_no': p['mrnB'],
        'Patient_name': p['name'],
        'Date': f"{pad2(p['d'])}/{pad2(p['m'])}/{p['y']}",
        'Gender': g_map[p['gender']],
        'Lab': {
            'item': 'glucose',
            'result': round(p['glu'] / 18.016, 2),
            'unit': 'mmol/L',
        },
        'Rx': [{'Brand': 'Glucophage', 'Sig': '500 mg bid', 'Date': to_b(DB)}] if p['c']['metB'] else [],
        'Allergy': [{'Substance': 'Penicillin', 'Reaction': '皮疹', 'Date': to_b(DB)}] if p['c']['algB'] else [],
        'HbA1c': {'Result': p['c']['a1cB'], 'Date': to_b(DB)},
    }


def rx_a(p: dict) -> list:
    items = []
    if p['c']['metA']:
        items.append(','.join([p['mrnA'], 'Metformin', '500mg BID', to_a(DA)]))
    if p['c']['amoxA']:
        items.append(','.join([p['mrnA'], 'Amoxicillin', '500mg TID', to_a(DAMOX)]))
    return items


def lab_a(p: dict) -> str:
    return ','.join([p['mrnA'], 'HbA1c', str(p['c']['a1cA']), '%', to_a(DA)])


def build_patient_record(pid: str, name: str, birth: str, gender: str, mg: int, mrn: str, src: str) -> dict:
    return {
        'src': src,
        'patient': {
            'resourceType': 'Patient',
            'id': pid,
            'meta': {'profile': [PAT]},
            'identifier': [{
                'use': 'official',
                'type': {'coding': [{'system': V2, 'code': 'MR'}]},
                'system': NS[src],
                'value': mrn,
            }],
            'name': [{'use': 'usual', 'text': name, 'family': name[:1], 'given': [name[1:]]}],
            'gender': gender,
            'birthDate': birth,
        },
        'observation': {
            'resourceType': 'Observation',
            'id': 'obs-' + pid,
            'meta': {'profile': [OBS]},
            'status': 'final',
            'category': [{'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/observation-category', 'code': 'laboratory'}]}],
            'code': {
                'coding': [{'system': 'http://loinc.org', 'code': '2345-7', 'display': 'Glucose [Mass/volume] in Serum or Plasma'}],
                'text': '血糖',
            },
            'subject': {'reference': 'Patient/' + pid},
            'effectiveDateTime': date.today().isoformat(),
            'valueQuantity': {'value': mg, 'unit': 'mg/dL', 'system': 'http://unitsofmeasure.org', 'code': 'mg/dL'},
        },
        'extra': [],
    }


def sub(pid: str) -> dict:
    return {'reference': 'Patient/' + pid}


def mk_med(pid: str, k: str, name: str, dose: str, dt: str) -> dict:
    key = name.lower().split(' ')[0]
    code, disp = DRUGS.get(key, ('', name))
    return {
        'resourceType': 'MedicationRequest',
        'id': f'rx-{pid}-{k}',
        'meta': {'profile': [MED]},
        'status': 'active',
        'intent': 'order',
        'medicationCodeableConcept': {'coding': [{'system': ATC, 'code': code, 'display': disp}], 'text': name},
        'subject': sub(pid),
        'authoredOn': dt,
        'dosageInstruction': [{'text': dose}],
    }


def mk_alg(pid: str, k: str, name: str, rx: str, dt: str) -> dict:
    code, disp = ALLERGENS.get(name.lower(), ('', name))
    return {
        'resourceType': 'AllergyIntolerance',
        'id': f'alg-{pid}-{k}',
        'meta': {'profile': [ALG]},
        'clinicalStatus': {'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/allergyintolerance-clinical', 'code': 'active'}]},
        'code': {'coding': [{'system': ATC, 'code': code, 'display': disp}], 'text': name},
        'patient': sub(pid),
        'recordedDate': dt,
        'reaction': [{'manifestation': [{'text': rx}]}],
    }


def mk_a1c(pid: str, k: str, val: float, dt: str) -> dict:
    return {
        'resourceType': 'Observation',
        'id': f'a1c-{pid}-{k}',
        'meta': {'profile': [OBS]},
        'status': 'final',
        'category': [{'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/observation-category', 'code': 'laboratory'}]}],
        'code': {'coding': [{'system': 'http://loinc.org', 'code': '4548-4', 'display': 'Hemoglobin A1c/Hemoglobin.total in Blood'}], 'text': 'HbA1c'},
        'subject': sub(pid),
        'effectiveDateTime': dt,
        'valueQuantity': {'value': val, 'unit': '%', 'system': 'http://unitsofmeasure.org', 'code': '%'},
    }


def conv_extra_a(pid: str, rx_list: list, lab_line: str) -> list:
    out = []
    for n, line in enumerate(rx_list):
        _, drug, dose, dt = line.split(',')
        out.append(mk_med(pid, f'a{n}', drug, dose, dt.replace('/', '-')))
    _, _, val, _, dt = lab_line.split(',')
    out.append(mk_a1c(pid, 'a', float(val), dt.replace('/', '-')))
    return out


def conv_extra_b(pid: str, obj: dict, fmt: str) -> list:
    out = []
    for n, r in enumerate(obj.get('Rx', [])):
        out.append(mk_med(pid, f'b{n}', r['Brand'], r['Sig'], from_b(r['Date'], fmt)))
    for n, a in enumerate(obj.get('Allergy', [])):
        out.append(mk_alg(pid, f'b{n}', a['Substance'], a['Reaction'], from_b(a['Date'], fmt)))
    out.append(mk_a1c(pid, 'b', obj['HbA1c']['Result'], from_b(obj['HbA1c']['Date'], fmt)))
    return out


def conv_a(line: str, pid: str) -> dict:
    mrn, name, dt, g, _, val, _ = line.split(',')
    y, m, d = dt.split('/')
    gender = {'0': 'male', '1': 'female'}.get(g, 'unknown')
    return build_patient_record(pid, name, f"{y}-{m}-{d}", gender, int(float(val)), mrn, 'a')


def conv_b(obj: dict, pid: str, fmt: str) -> dict:
    a, b, y = obj['Date'].split('/')
    d = a if fmt == 'dmy' else b
    m = b if fmt == 'dmy' else a
    gender = {'m': 'male', 'f': 'female'}.get(obj['Gender'], 'unknown')
    mg = js_round(obj['Lab']['result'] * 18.016)
    return build_patient_record(pid, obj['Patient_name'], f"{y}-{m}-{d}", gender, mg, obj['Chart_no'], 'b')


def to_bundle(items) -> dict:
    records = items if isinstance(items, list) else [items]
    entry = []
    for b in records:
        entry.append({'fullUrl': BASE + 'Patient/' + b['patient']['id'], 'resource': b['patient']})
        entry.append({'fullUrl': BASE + 'Observation/' + b['observation']['id'], 'resource': b['observation']})
        for r in b.get('extra', []):
            entry.append({'fullUrl': f"{BASE}{r['resourceType']}/{r['id']}", 'resource': r})
    return {'resourceType': 'Bundle', 'type': 'collection', 'entry': entry}


def valid_date(s: str) -> bool:
    if not s or len(s) != 10:
        return False
    try:
        datetime.strptime(s, '%Y-%m-%d')
        return True
    except ValueError:
        return False


def tw_check(b: dict) -> list:
    P = b['patient']
    O = b['observation']
    bad = []

    def chk(ok: bool, msg: str):
        if not ok and msg not in bad:
            bad.append(msg)

    mr = None
    for ident in P.get('identifier', []):
        codings = ident.get('type', {}).get('coding', [])
        if any(c.get('system') == V2 and c.get('code') == 'MR' for c in codings):
            mr = ident
            break

    chk(PAT in P.get('meta', {}).get('profile', []), 'Patient 缺 meta.profile')
    chk(len(P.get('identifier', [])) >= 1, 'identifier 至少 1 筆')
    chk(mr is not None, '缺病歷號 slice（type 須為 v2-0203 的 MR）')
    chk(mr is None or bool(mr.get('system') and mr.get('value')), '病歷號須有 system 與 value')
    chk(mr is None or mr.get('use') == 'official', '病歷號 use 須為 official')
    chk(any(n.get('use') == 'usual' and (n.get('text') or n.get('family')) for n in P.get('name', [])), '姓名須有 usual 且含 text 或 family')
    chk(P.get('gender') in ['male', 'female', 'other', 'unknown'], 'gender 須為 AdministrativeGender 值')
    chk(valid_date(P.get('birthDate', '')), 'birthDate 須為有效日期 YYYY-MM-DD')

    chk(OBS in O.get('meta', {}).get('profile', []), 'Observation 缺 meta.profile')
    chk(bool(O.get('status')), 'Observation 缺 status')
    coding0 = (O.get('code', {}).get('coding') or [{}])[0]
    chk(bool(coding0.get('system') and coding0.get('code')), 'Observation.code 須有編碼')
    chk(str(O.get('subject', {}).get('reference', '')).startswith('Patient/'), 'Observation.subject 須參照 Patient')
    chk(any(any(x.get('code') == 'laboratory' for x in c.get('coding', [])) for c in O.get('category', [])), 'Observation.category 須含 laboratory')

    prof_map = {'MedicationRequest': MED, 'AllergyIntolerance': ALG, 'Observation': OBS}
    for r in b.get('extra', []):
        rt = r.get('resourceType')
        chk(prof_map.get(rt) in r.get('meta', {}).get('profile', []), f'{rt} 缺 meta.profile')
        if rt == 'MedicationRequest':
            chk(bool(r.get('status') and r.get('intent') and r.get('subject') and r.get('medicationCodeableConcept')), 'MedicationRequest 缺必要欄位')
            chk(valid_date(r.get('authoredOn', '')), 'MedicationRequest.authoredOn 日期無效')
        elif rt == 'AllergyIntolerance':
            chk(bool(r.get('code') and r.get('patient')), 'AllergyIntolerance 須有 code 與 patient')
            chk(valid_date(r.get('recordedDate', '')), 'AllergyIntolerance.recordedDate 日期無效')
        elif rt == 'Observation':
            chk(bool(r.get('status') and r.get('code') and r.get('subject')), 'HbA1c Observation 缺必要欄位')
            chk(valid_date(r.get('effectiveDateTime', '')), 'HbA1c 檢驗日期無效')

    return bad


def valid_simple(s: str) -> bool:
    return valid_date(s)


def same_patient(b: dict, p: dict) -> bool:
    expected_mrn = p['mrnA'] if b['src'] == 'a' else p['mrnB']
    return (
        b['patient']['name'][0]['text'] == p['name']
        and b['patient']['birthDate'] == p['birth']
        and valid_simple(b['patient']['birthDate'])
        and b['patient']['gender'] == p['gender']
        and b['observation']['valueQuantity']['value'] == p['glu']
        and b['patient']['identifier'][0]['value'] == expected_mrn
    )


def aggregate_clinical(i: int) -> dict:
    L, M, G = [], [], []
    for src_label, b in [('A', DB_STATE['outA'][i]), ('B', DB_STATE['outB'][i])]:
        for r in b.get('extra', []):
            rt = r.get('resourceType')
            if rt == 'Observation':
                L.append({'s': src_label, 'd': r['effectiveDateTime'], 'v': r['valueQuantity']['value']})
            elif rt == 'MedicationRequest':
                c = r['medicationCodeableConcept']['coding'][0]
                M.append({
                    's': src_label,
                    'name': r['medicationCodeableConcept']['text'],
                    'dose': r['dosageInstruction'][0]['text'],
                    'd': r['authoredOn'],
                    'atc': c['code'],
                    'gen': c['display'],
                })
            elif rt == 'AllergyIntolerance':
                c = r['code']['coding'][0]
                G.append({
                    's': src_label,
                    'name': r['code']['text'],
                    'rx': r['reaction'][0]['manifestation'][0]['text'],
                    'd': r['recordedDate'],
                    'atc': c['code'],
                })

    L.sort(key=lambda x: x['d'], reverse=True)
    M.sort(key=lambda x: x['d'], reverse=True)

    alerts = []
    for g in G:
        for m in M:
            if m['atc'] and g['atc'] and m['atc'].startswith(g['atc']):
                alerts.append({
                    'type': 'red',
                    'title': '過敏衝突：' + m['gen'],
                    'allergySrc': g['s'],
                    'allergyName': g['name'],
                    'reaction': g['rx'],
                    'medSrc': m['s'],
                    'medDate': m['d'],
                    'medGen': m['gen'],
                })

    seen_atc = []
    for m in M:
        if m['atc'] and m['atc'] not in seen_atc:
            seen_atc.append(m['atc'])

    for atc_code in seen_atc:
        ms = [m for m in M if m['atc'] == atc_code]
        if len({m['s'] for m in ms}) > 1:
            alerts.append({
                'type': 'amb',
                'title': '重複用藥：' + ms[0]['gen'],
                'items': [{'src': m['s'], 'name': m['name']} for m in ms],
            })

    return {'L': L, 'M': M, 'G': G, 'alerts': alerts}


def check_clinical_ok(i: int, p: dict) -> bool:
    c = aggregate_clinical(i)
    a = next((x for x in c['L'] if x['s'] == 'A'), None)
    b = next((x for x in c['L'] if x['s'] == 'B'), None)
    has_red = any(x['type'] == 'red' for x in c['alerts'])
    has_amb = any(x['type'] == 'amb' for x in c['alerts'])
    return (
        a is not None
        and b is not None
        and a['v'] == p['c']['a1cA']
        and b['v'] == p['c']['a1cB']
        and a['d'] == DA
        and b['d'] == DB
        and has_red == bool(p['c']['amoxA'] and p['c']['algB'])
        and has_amb == bool(p['c']['metA'] and p['c']['metB'])
    )


def inject_random_errors(truth: list, out_a: list, out_b: list):
    n = len(truth)
    if n == 0:
        return
    candidates = list(range(1, n)) if n >= 2 else [0]
    err_count = max(1, round(len(candidates) * 0.18))
    chosen = random.sample(candidates, min(err_count, len(candidates)))

    error_modes = [
        'missing_profile',
        'bad_mrn_slice',
        'invalid_birthdate',
        'bad_gender',
        'missing_obs_code',
        'missing_name_use',
    ]

    for idx in chosen:
        target = out_a[idx] if random.random() < 0.5 else out_b[idx]
        mode = random.choice(error_modes)
        if mode == 'missing_profile':
            target['patient']['meta']['profile'] = []
        elif mode == 'bad_mrn_slice':
            target['patient']['identifier'][0]['type']['coding'][0]['code'] = 'PI'
        elif mode == 'invalid_birthdate':
            target['patient']['birthDate'] = '1995-02-30'
        elif mode == 'bad_gender':
            target['patient']['gender'] = 'M'
        elif mode == 'missing_obs_code':
            target['observation']['code']['coding'] = []
        elif mode == 'missing_name_use':
            target['patient']['name'][0]['use'] = 'nickname'


class FhirInteropHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {args[0]}")

    def send_cors_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_cors_headers()
        self.end_headers()

    def send_json(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_cors_headers()
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json_body(self) -> dict:
        length = int(self.headers.get('Content-Length', 0))
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode('utf-8')
        return json.loads(raw)

    def do_GET(self):
        parsed = urlparse(self.path)
        pathname = parsed.path

        if pathname in ('/', '/api/health'):
            return self.send_json(200, {
                'status': 'ok',
                'service': 'TW Core FHIR Interop Backend API',
                'endpoints': [
                    'POST /api/generate',
                    'GET /api/fhir/<index>',
                    'GET /api/download/A',
                    'GET /api/download/B',
                    'POST /api/clinical-view',
                ]
            })

        if pathname.startswith('/api/fhir/'):
            try:
                idx = max(0, int(pathname.split('/')[-1]))
            except ValueError:
                idx = 0
            if idx >= len(DB_STATE['truth']):
                return self.send_json(404, {'error': '找不到該病人資料'})
            return self.send_json(200, {
                'bundleA': to_bundle(DB_STATE['outA'][idx]),
                'bundleB': to_bundle(DB_STATE['outB'][idx]),
            })

        if pathname in ('/api/download/A', '/api/download/B'):
            is_a = pathname.endswith('/A')
            items = DB_STATE['outA'] if is_a else DB_STATE['outB']
            filename = 'hospital-A-fhir-bundle.json' if is_a else 'hospital-B-fhir-bundle.json'
            body = json.dumps(to_bundle(items), ensure_ascii=False, indent=2).encode('utf-8')
            self.send_response(200)
            self.send_cors_headers()
            self.send_header('Content-Type', 'application/fhir+json; charset=utf-8')
            self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_json(404, {'error': 'Not Found'})

    def do_POST(self):
        parsed = urlparse(self.path)
        pathname = parsed.path

        if pathname == '/api/generate':
            try:
                body = self.read_json_body()
                n = max(1, int(body.get('n') or 5))
                edge = bool(body.get('edge'))
                fmt = 'mdy' if body.get('fmt') == 'mdy' else 'dmy'

                truth = gen_patients(n, edge)
                lines_a = [format_raw_a(p) for p in truth]
                json_b = [format_raw_b(p) for p in truth]
                rx_lines_a = [rx_a(p) for p in truth]
                lab_lines_a = [lab_a(p) for p in truth]

                flat_rx = [line for sub_list in rx_lines_a for line in sub_list]
                raw_text_a = (
                    'MRN,Name,Date,Gender,Test,Value,Unit\n'
                    + '\n'.join(lines_a)
                    + '\n\n處方\nMRN,Drug,Dose,Date\n'
                    + '\n'.join(flat_rx)
                    + '\n\n檢驗\nMRN,Test,Value,Unit,Date\n'
                    + '\n'.join(lab_lines_a)
                )

                out_a = [conv_a(l, truth[i]['id']) for i, l in enumerate(lines_a)]
                out_b = [conv_b(o, truth[i]['id'], fmt) for i, o in enumerate(json_b)]
                for i, b in enumerate(out_a):
                    b['extra'] = conv_extra_a(truth[i]['id'], rx_lines_a[i], lab_lines_a[i])
                for i, b in enumerate(out_b):
                    b['extra'] = conv_extra_b(truth[i]['id'], json_b[i], fmt)

                if edge:
                    inject_random_errors(truth, out_a, out_b)

                DB_STATE.update({
                    'truth': truth,
                    'rawTextA': raw_text_a,
                    'rawJsonB': json_b,
                    'outA': out_a,
                    'outB': out_b,
                    'logs': [],
                    'lastKey': '',
                })

                tw_ok_count = 0
                tw_rows = []
                for i, p in enumerate(truth):
                    err_a = tw_check(out_a[i])
                    err_b = tw_check(out_b[i])
                    if not err_a:
                        tw_ok_count += 1
                    if not err_b:
                        tw_ok_count += 1
                    tw_rows.append({'id': p['id'], 'name': p['name'], 'errA': err_a, 'errB': err_b})

                test_pass_count = 0
                test_rows = []
                for i, p in enumerate(truth):
                    ok_a = same_patient(out_a[i], p)
                    ok_b = same_patient(out_b[i], p)
                    ok_clin = check_clinical_ok(i, p)
                    ok_all = ok_a and ok_b and ok_clin
                    if ok_all:
                        test_pass_count += 1
                    test_rows.append({
                        'id': p['id'],
                        'name': p['name'],
                        'birth': p['birth'],
                        'gender': p['gender'],
                        'okA': ok_a,
                        'okB': ok_b,
                        'okClin': ok_clin,
                        'okAll': ok_all,
                    })

                return self.send_json(200, {
                    'n': n,
                    'ambCount': sum(1 for p in truth if p['d'] <= 12),
                    'rawTextA': raw_text_a,
                    'rawJsonB': json_b,
                    'patients': [{'id': p['id'], 'name': p['name']} for p in truth],
                    'twValidation': {'okCount': tw_ok_count, 'total': len(truth) * 2, 'rows': tw_rows},
                    'tests': {'passCount': test_pass_count, 'total': len(truth), 'rows': test_rows},
                })
            except Exception as e:
                return self.send_json(400, {'error': f'請求格式錯誤: {e}'})

        if pathname == '/api/clinical-view':
            try:
                body = self.read_json_body()
                idx = max(0, int(body.get('index') or 0))
                role = body.get('role') or 'guest'
                consent = bool(body.get('consent'))

                if idx >= len(DB_STATE['truth']):
                    return self.send_json(404, {'error': '無病人資料'})

                p = DB_STATE['truth'][idx]
                if role == 'guest':
                    return self.send_json(403, {'locked': True, 'message': '訪客無權限查看病歷。', 'logs': DB_STATE['logs']})
                if role == 'doctor' and not consent:
                    return self.send_json(403, {'locked': True, 'message': '需病人授權後，醫師才能調閱。', 'logs': DB_STATE['logs']})

                if role == 'doctor' and DB_STATE['lastKey'] != idx:
                    DB_STATE['lastKey'] = idx
                    now_str = datetime.now().strftime('%H:%M:%S')
                    DB_STATE['logs'].append(f"{now_str} 陳醫師查閱 {p['id']} {p['name']}")

                pt = DB_STATE['outA'][idx]['patient']
                clinical = aggregate_clinical(idx)
                return self.send_json(200, {
                    'locked': False,
                    'role': role,
                    'patient': {
                        'id': pt['id'],
                        'name': pt['name'][0]['text'],
                        'gender': pt['gender'],
                        'birthDate': pt['birthDate'],
                    },
                    'clinical': clinical,
                    'logs': DB_STATE['logs'],
                })
            except Exception as e:
                return self.send_json(400, {'error': f'請求格式錯誤: {e}'})

        self.send_json(404, {'error': 'Not Found'})


if __name__ == '__main__':
    server = ThreadingHTTPServer(('0.0.0.0', PORT), FhirInteropHandler)
    print(f"==================================================")
    print(f"TW Core FHIR 後端 API 已啟動（支援 CORS 跨域連線）")
    print(f"API 位址： http://localhost:{PORT}")
    print(f"==================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n伺服器已關閉。")
