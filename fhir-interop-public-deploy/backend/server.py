import json
import math
import os
import random
import uuid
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


def new_guid() -> str:
    return str(uuid.uuid4())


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


def sub(patient_guid: str) -> dict:
    return {'reference': f'urn:uuid:{patient_guid}'}


def build_patient_record(display_id: str, name: str, birth: str, gender: str, mg: int, mrn: str, src: str) -> dict:
    patient_guid = new_guid()
    obs_guid = new_guid()
    return {
        'displayId': display_id,
        'src': src,
        'patient': {
            'resourceType': 'Patient',
            'id': patient_guid,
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
            'id': obs_guid,
            'meta': {'profile': [OBS]},
            'status': 'final',
            'category': [{'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/observation-category', 'code': 'laboratory'}]}],
            'code': {
                'coding': [{'system': 'http://loinc.org', 'code': '2345-7', 'display': 'Glucose [Mass/volume] in Serum or Plasma'}],
                'text': '血糖',
            },
            'subject': sub(patient_guid),
            'effectiveDateTime': date.today().isoformat(),
            'valueQuantity': {'value': mg, 'unit': 'mg/dL', 'system': 'http://unitsofmeasure.org', 'code': 'mg/dL'},
        },
        'extra': [],
    }


def mk_med(patient_guid: str, name: str, dose: str, dt: str) -> dict:
    key = name.lower().split(' ')[0]
    code, disp = DRUGS.get(key, ('', name))
    return {
        'resourceType': 'MedicationRequest',
        'id': new_guid(),
        'meta': {'profile': [MED]},
        'status': 'active',
        'intent': 'order',
        'medicationCodeableConcept': {'coding': [{'system': ATC, 'code': code, 'display': disp}], 'text': name},
        'subject': sub(patient_guid),
        'authoredOn': dt,
        'dosageInstruction': [{'text': dose}],
    }


def mk_alg(patient_guid: str, name: str, rx: str, dt: str) -> dict:
    code, disp = ALLERGENS.get(name.lower(), ('', name))
    return {
        'resourceType': 'AllergyIntolerance',
        'id': new_guid(),
        'meta': {'profile': [ALG]},
        'clinicalStatus': {'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/allergyintolerance-clinical', 'code': 'active'}]},
        'code': {'coding': [{'system': ATC, 'code': code, 'display': disp}], 'text': name},
        'patient': sub(patient_guid),
        'recordedDate': dt,
        'reaction': [{'manifestation': [{'text': rx}]}],
    }


def mk_a1c(patient_guid: str, val: float, dt: str) -> dict:
    return {
        'resourceType': 'Observation',
        'id': new_guid(),
        'meta': {'profile': [OBS]},
        'status': 'final',
        'category': [{'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/observation-category', 'code': 'laboratory'}]}],
        'code': {'coding': [{'system': 'http://loinc.org', 'code': '4548-4', 'display': 'Hemoglobin A1c/Hemoglobin.total in Blood'}], 'text': 'HbA1c'},
        'subject': sub(patient_guid),
        'effectiveDateTime': dt,
        'valueQuantity': {'value': val, 'unit': '%', 'system': 'http://unitsofmeasure.org', 'code': '%'},
    }


def conv_extra_a(patient_guid: str, rx_list: list, lab_line: str) -> list:
    out = []
    for line in rx_list:
        _, drug, dose, dt = line.split(',')
        out.append(mk_med(patient_guid, drug, dose, dt.replace('/', '-')))
    _, _, val, _, dt = lab_line.split(',')
    out.append(mk_a1c(patient_guid, float(val), dt.replace('/', '-')))
    return out


def conv_extra_b(patient_guid: str, obj: dict, fmt: str) -> list:
    out = []
    for r in obj.get('Rx', []):
        out.append(mk_med(patient_guid, r['Brand'], r['Sig'], from_b(r['Date'], fmt)))
    for a in obj.get('Allergy', []):
        out.append(mk_alg(patient_guid, a['Substance'], a['Reaction'], from_b(a['Date'], fmt)))
    out.append(mk_a1c(patient_guid, obj['HbA1c']['Result'], from_b(obj['HbA1c']['Date'], fmt)))
    return out


def conv_a(line: str, display_id: str) -> dict:
    mrn, name, dt, g, _, val, _ = line.split(',')
    y, m, d = dt.split('/')
    gender = {'0': 'male', '1': 'female'}.get(g, 'unknown')
    return build_patient_record(display_id, name, f"{y}-{m}-{d}", gender, int(float(val)), mrn, 'a')


def conv_b(obj: dict, display_id: str, fmt: str) -> dict:
    a, b, y = obj['Date'].split('/')
    d = a if fmt == 'dmy' else b
    m = b if fmt == 'dmy' else a
    gender = {'m': 'male', 'f': 'female'}.get(obj['Gender'], 'unknown')
    mg = js_round(obj['Lab']['result'] * 18.016)
    return build_patient_record(display_id, obj['Patient_name'], f"{y}-{m}-{d}", gender, mg, obj['Chart_no'], 'b')


def to_bundle(items) -> dict:
    records = items if isinstance(items, list) else [items]
    entry = []
    for b in records:
        entry.append({'fullUrl': f"urn:uuid:{b['patient']['id']}", 'resource': b['patient']})
        entry.append({'fullUrl': f"urn:uuid:{b['observation']['id']}", 'resource': b['observation']})
        for r in b.get('extra', []):
            entry.append({'fullUrl': f"urn:uuid:{r['id']}", 'resource': r})
    return {'resourceType': 'Bundle', 'type': 'collection', 'entry': entry}


def valid_date(s: str) -> bool:
    if not s or len(s) != 10:
        return False
    try:
        datetime.strptime(s, '%Y-%m-%d')
        return True
    except ValueError:
        return False


def valid_patient_ref(ref: str) -> bool:
    if not isinstance(ref, str) or not ref:
        return False
    return ref.startswith('Patient/') or ref.startswith('urn:uuid:')


def check_patient_resource(P: dict) -> list:
    """回傳 (field, reason) 列表"""
    errs = []
    if PAT not in (P.get('meta') or {}).get('profile', []):
        errs.append(('meta.profile', 'Patient 缺 TW Core meta.profile'))

    identifiers = P.get('identifier') or []
    if len(identifiers) < 1:
        errs.append(('identifier', 'identifier 至少 1 筆'))

    mr = None
    for ident in identifiers:
        if not isinstance(ident, dict):
            continue
        codings = (ident.get('type') or {}).get('coding') or []
        if any(isinstance(c, dict) and c.get('system') == V2 and c.get('code') == 'MR' for c in codings):
            mr = ident
            break

    if mr is None:
        errs.append(('identifier.type', '缺病歷號 slice（type 須為 v2-0203 的 MR）'))
    else:
        if not (mr.get('system') and mr.get('value')):
            errs.append(('identifier.value', '病歷號須有 system 與 value'))
        if mr.get('use') != 'official':
            errs.append(('identifier.use', '病歷號 use 須為 official'))

    names = P.get('name') or []
    if not any(isinstance(n, dict) and n.get('use') == 'usual' and (n.get('text') or n.get('family')) for n in names):
        errs.append(('name', '姓名須有 usual 且含 text 或 family'))

    if P.get('gender') not in ['male', 'female', 'other', 'unknown']:
        errs.append(('gender', f"gender '{P.get('gender')}' 非合法 AdministrativeGender 值（須為 male/female/other/unknown）"))

    if not valid_date(P.get('birthDate', '')):
        errs.append(('birthDate', f"birthDate '{P.get('birthDate', '')}' 須為有效日期 YYYY-MM-DD"))

    return errs


def check_observation_resource(O: dict) -> list:
    errs = []
    if OBS not in (O.get('meta') or {}).get('profile', []):
        errs.append(('meta.profile', 'Observation 缺 TW Core meta.profile'))
    if not O.get('status'):
        errs.append(('status', 'Observation 缺 status'))
    coding0 = ((O.get('code') or {}).get('coding') or [{}])[0]
    if not (isinstance(coding0, dict) and coding0.get('system') and coding0.get('code')):
        errs.append(('code.coding', 'Observation.code 須有 system 與 code 編碼'))
    ref = (O.get('subject') or {}).get('reference', '')
    if not valid_patient_ref(ref):
        errs.append(('subject.reference', 'Observation.subject 須參照 Patient（Patient/<id> 或 urn:uuid:<GUID>）'))
    cats = O.get('category') or []
    if not any(any(isinstance(x, dict) and x.get('code') == 'laboratory' for x in (c.get('coding') or [])) for c in cats if isinstance(c, dict)):
        errs.append(('category', 'Observation.category 須含 laboratory'))
    eff = O.get('effectiveDateTime')
    if eff is not None and not valid_date(eff):
        errs.append(('effectiveDateTime', f"effectiveDateTime '{eff}' 日期無效"))
    return errs


def check_medication_resource(M: dict) -> list:
    errs = []
    if MED not in (M.get('meta') or {}).get('profile', []):
        errs.append(('meta.profile', 'MedicationRequest 缺 TW Core meta.profile'))
    if not M.get('status'):
        errs.append(('status', 'MedicationRequest 缺 status'))
    if not M.get('intent'):
        errs.append(('intent', 'MedicationRequest 缺 intent'))
    if not M.get('medicationCodeableConcept'):
        errs.append(('medicationCodeableConcept', 'MedicationRequest 缺藥品編碼'))
    ref = (M.get('subject') or {}).get('reference', '')
    if not valid_patient_ref(ref):
        errs.append(('subject.reference', 'MedicationRequest.subject 須參照 Patient'))
    if not valid_date(M.get('authoredOn', '')):
        errs.append(('authoredOn', f"authoredOn '{M.get('authoredOn', '')}' 日期無效"))
    return errs


def check_allergy_resource(A: dict) -> list:
    errs = []
    if ALG not in (A.get('meta') or {}).get('profile', []):
        errs.append(('meta.profile', 'AllergyIntolerance 缺 TW Core meta.profile'))
    if not A.get('code'):
        errs.append(('code', 'AllergyIntolerance 須有過敏原 code'))
    ref = (A.get('patient') or {}).get('reference', '')
    if not valid_patient_ref(ref):
        errs.append(('patient.reference', 'AllergyIntolerance.patient 須參照 Patient'))
    if not valid_date(A.get('recordedDate', '')):
        errs.append(('recordedDate', f"recordedDate '{A.get('recordedDate', '')}' 日期無效"))
    return errs


def tw_check(b: dict) -> list:
    bad = []
    for _, msg in check_patient_resource(b['patient']):
        if msg not in bad:
            bad.append(msg)
    for _, msg in check_observation_resource(b['observation']):
        if msg not in bad:
            bad.append(msg)
    for r in b.get('extra', []):
        rt = r.get('resourceType')
        sub_errs = []
        if rt == 'MedicationRequest':
            sub_errs = check_medication_resource(r)
        elif rt == 'AllergyIntolerance':
            sub_errs = check_allergy_resource(r)
        elif rt == 'Observation':
            sub_errs = check_observation_resource(r)
        for _, msg in sub_errs:
            if msg not in bad:
                bad.append(msg)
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


def _make_error_item(record_index: int, resource_type: str, field: str, reason: str, target_label: str = '') -> dict:
    prefix = f"第 {record_index} 筆" + (f"（{target_label}）" if target_label else "")
    return {
        'index': record_index,
        'resourceType': resource_type,
        'field': field,
        'reason': reason,
        'summary': f"{prefix}｜欄位 [{field}]：{reason}",
    }


def _resolve_patient_key(ref: str, patient_lookup: dict):
    """將 subject/patient reference 解析為 patient_lookup 中的鍵值"""
    if not isinstance(ref, str) or not ref:
        return None
    if ref in patient_lookup:
        return ref
    if ref.startswith('Patient/'):
        raw_id = ref.split('/', 1)[1]
        if f'Patient/{raw_id}' in patient_lookup:
            return f'Patient/{raw_id}'
        if raw_id in patient_lookup:
            return raw_id
    if ref.startswith('urn:uuid:'):
        raw_uuid = ref.split('urn:uuid:', 1)[1]
        if f'urn:uuid:{raw_uuid}' in patient_lookup:
            return f'urn:uuid:{raw_uuid}'
        if f'Patient/{raw_uuid}' in patient_lookup:
            return f'Patient/{raw_uuid}'
    return None


def fail_fast_ingest(raw_content: str) -> dict:
    """
    前置檢核攔截引擎 (Fail-Fast Gatekeeper):
    - 每次呼叫產生唯一 uploadId (uuid4)，通過或退件皆回傳。
    - 支援 FHIR Bundle（檢查所有資源並依 subject/patient reference 對應病人）、B 院 JSON、A 院 CSV。
    - 不自動修改任何資料；只要任一筆有錯，收集全部錯誤（含第幾筆、欄位、原因）並以 HTTP 422 整份退回。
    """
    upload_id = new_guid()
    text = (raw_content or '').strip()
    if not text:
        err = _make_error_item(1, 'File', 'content', '上傳檔案內容為空，無法解析')
        return {
            'uploadId': upload_id,
            'accepted': False,
            'httpStatus': 422,
            'stage': '第一關：檔案格式解析',
            'errors': [err],
            'reasons': [err['summary']],
        }

    errors = []
    detected_format = ''
    validated_patients = []

    if text.startswith('{') or text.startswith('['):
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as e:
            err = _make_error_item(1, 'JSON', f'line:{e.lineno},col:{e.colno}', f'JSON 語法毀損：{e.msg}')
            return {
                'uploadId': upload_id,
                'accepted': False,
                'httpStatus': 422,
                'stage': '第一關：JSON 語法解析失敗',
                'errors': [err],
                'reasons': [err['summary']],
            }

        # 情況 1: 標準 FHIR Bundle JSON（檢查所有 entry，依 reference 對應所有病人）
        if isinstance(parsed, dict) and parsed.get('resourceType') == 'Bundle':
            detected_format = 'FHIR R4 Bundle JSON'
            entries = parsed.get('entry')
            if not isinstance(entries, list) or len(entries) == 0:
                err = _make_error_item(1, 'Bundle', 'entry', 'Bundle 缺少 entry 陣列或內容為空')
                return {
                    'uploadId': upload_id,
                    'accepted': False,
                    'httpStatus': 422,
                    'stage': '第一關：FHIR Bundle 結構解析',
                    'format': detected_format,
                    'errors': [err],
                    'reasons': [err['summary']],
                }

            patient_lookup = {}
            patient_entries = []
            clinical_entries = []

            # 先蒐集所有 Patient 建立索引（支援 fullUrl 與 Patient/<id> 對應）
            for entry_idx, entry in enumerate(entries, start=1):
                if not isinstance(entry, dict) or not isinstance(entry.get('resource'), dict):
                    errors.append(_make_error_item(entry_idx, 'Bundle.entry', 'resource', 'entry 缺少合法的 resource 物件'))
                    continue
                res = entry['resource']
                rt = res.get('resourceType')
                if not rt:
                    errors.append(_make_error_item(entry_idx, 'Resource', 'resourceType', '缺少 resourceType 欄位'))
                    continue

                if rt == 'Patient':
                    pt_name = ((res.get('name') or [{}])[0] if isinstance(res.get('name'), list) and res.get('name') else {}).get('text', '')
                    pt_label = f"Patient {pt_name}".strip() if pt_name else f"Patient #{len(patient_entries) + 1}"
                    patient_entries.append((entry_idx, res, pt_label))

                    full_url = entry.get('fullUrl', '')
                    res_id = res.get('id', '')
                    if full_url:
                        patient_lookup[full_url] = res
                    if res_id:
                        patient_lookup[f'Patient/{res_id}'] = res
                        patient_lookup[res_id] = res
                        patient_lookup[f'urn:uuid:{res_id}'] = res
                else:
                    clinical_entries.append((entry_idx, res))

            if len(patient_entries) == 0:
                errors.append(_make_error_item(1, 'Bundle', 'entry', 'FHIR Bundle 至少須包含 1 筆 Patient 資源'))

            # 逐一檢查所有 Patient 資源（不因第一筆錯就停止，完整列出所有錯誤）
            for entry_idx, pt_res, pt_label in patient_entries:
                for field, msg in check_patient_resource(pt_res):
                    errors.append(_make_error_item(entry_idx, 'Patient', field, msg, pt_label))

            # 逐一檢查所有非 Patient 資源（Observation / MedicationRequest / AllergyIntolerance 等）及其病人 reference
            supported_clinical = {'Observation', 'MedicationRequest', 'AllergyIntolerance'}
            for entry_idx, res in clinical_entries:
                rt = res.get('resourceType')
                if rt not in supported_clinical:
                    errors.append(_make_error_item(entry_idx, rt, 'resourceType', f"不支援的 FHIR 資源類型 '{rt}'"))
                    continue

                if rt == 'Observation':
                    ref_field = 'subject.reference'
                    ref_val = (res.get('subject') or {}).get('reference', '')
                    for field, msg in check_observation_resource(res):
                        errors.append(_make_error_item(entry_idx, 'Observation', field, msg))
                elif rt == 'MedicationRequest':
                    ref_field = 'subject.reference'
                    ref_val = (res.get('subject') or {}).get('reference', '')
                    for field, msg in check_medication_resource(res):
                        errors.append(_make_error_item(entry_idx, 'MedicationRequest', field, msg))
                elif rt == 'AllergyIntolerance':
                    ref_field = 'patient.reference'
                    ref_val = (res.get('patient') or {}).get('reference', '')
                    for field, msg in check_allergy_resource(res):
                        errors.append(_make_error_item(entry_idx, 'AllergyIntolerance', field, msg))

                # 驗證 reference 是否能對應到 Bundle 內的 Patient
                if ref_val:
                    matched_key = _resolve_patient_key(ref_val, patient_lookup)
                    if matched_key is None:
                        errors.append(_make_error_item(
                            entry_idx,
                            rt,
                            ref_field,
                            f"找不到對應的病人資源（reference='{ref_val}' 未出現在 Bundle 的 Patient 中）"
                        ))

            if errors:
                return {
                    'uploadId': upload_id,
                    'accepted': False,
                    'httpStatus': 422,
                    'stage': '第二關：FHIR Bundle 全資源與參照完整性檢核未通過',
                    'format': detected_format,
                    'errorCount': len(errors),
                    'errors': errors,
                    'reasons': [e['summary'] for e in errors],
                }

            for _, pt_res, _ in patient_entries:
                pt_name = ((pt_res.get('name') or [{}])[0]).get('text', '未命名')
                mrn_val = ((pt_res.get('identifier') or [{}])[0]).get('value', '')
                validated_patients.append({
                    'id': pt_res.get('id'),
                    'mrn': mrn_val,
                    'name': pt_name,
                    'birthDate': pt_res.get('birthDate'),
                    'gender': pt_res.get('gender'),
                })

            return {
                'uploadId': upload_id,
                'accepted': True,
                'httpStatus': 200,
                'stage': '全資源與參照檢核全數通過，已核准放行',
                'format': detected_format,
                'patientCount': len(validated_patients),
                'resourceCount': len(entries),
                'patientSummary': validated_patients[0],
                'patients': validated_patients,
            }

        # 情況 2: B 院原始 JSON 格式（支援單筆 dict 或多筆 list）
        elif (isinstance(parsed, dict) and 'Chart_no' in parsed) or (isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict) and 'Chart_no' in parsed[0]):
            detected_format = 'B 院 JSON 格式'
            items = parsed if isinstance(parsed, list) else [parsed]
            required_keys = ['Chart_no', 'Patient_name', 'Date', 'Gender', 'Lab']

            for idx, item in enumerate(items, start=1):
                if not isinstance(item, dict):
                    errors.append(_make_error_item(idx, 'B_JSON', 'record', '資料列必須為 JSON 物件'))
                    continue
                pt_label = item.get('Patient_name', '')
                missing = [k for k in required_keys if k not in item]
                if missing:
                    for mk in missing:
                        errors.append(_make_error_item(idx, 'B_JSON', mk, f'缺少必要欄位 {mk}', pt_label))
                    continue

                if item.get('Gender') not in ('m', 'f', 'x'):
                    errors.append(_make_error_item(idx, 'B_JSON', 'Gender', f"不合法的性別代碼 '{item.get('Gender')}'（僅允許 m / f / x）", pt_label))

                try:
                    rec = conv_b(item, f'EXT-{idx}', 'dmy')
                    for field, msg in check_patient_resource(rec['patient']):
                        errors.append(_make_error_item(idx, 'Patient', field, msg, pt_label))
                    for field, msg in check_observation_resource(rec['observation']):
                        errors.append(_make_error_item(idx, 'Observation', field, msg, pt_label))
                    if not errors:
                        validated_patients.append({
                            'id': rec['patient']['id'],
                            'mrn': item['Chart_no'],
                            'name': item['Patient_name'],
                            'birthDate': rec['patient']['birthDate'],
                            'gender': rec['patient']['gender'],
                        })
                except Exception as e:
                    errors.append(_make_error_item(idx, 'B_JSON', 'Date/Lab', f'日期或檢驗數值格式錯誤：{e}', pt_label))

            if errors:
                return {
                    'uploadId': upload_id,
                    'accepted': False,
                    'httpStatus': 422,
                    'stage': 'B 院 JSON 前置檢核未通過',
                    'format': detected_format,
                    'errorCount': len(errors),
                    'errors': errors,
                    'reasons': [e['summary'] for e in errors],
                }

            return {
                'uploadId': upload_id,
                'accepted': True,
                'httpStatus': 200,
                'stage': '檢核全數通過，已核准放行',
                'format': detected_format,
                'patientCount': len(validated_patients),
                'patientSummary': validated_patients[0],
                'patients': validated_patients,
            }

        else:
            err = _make_error_item(1, 'JSON', 'resourceType', '檔案既非標準 FHIR Bundle，也非已註冊的 B 院 JSON 格式')
            return {
                'uploadId': upload_id,
                'accepted': False,
                'httpStatus': 422,
                'stage': '第一關：未知的 JSON 結構',
                'format': '未知 JSON',
                'errorCount': 1,
                'errors': [err],
                'reasons': [err['summary']],
            }

    # 情況 3: A 院 CSV 格式（逐列檢查所有病人，收集全部錯誤）
    else:
        detected_format = 'A 院 CSV 格式'
        lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith('MRN,')]
        if not lines:
            err = _make_error_item(1, 'CSV', 'rows', 'CSV 檔案中找不到任何病人資料列')
            return {
                'uploadId': upload_id,
                'accepted': False,
                'httpStatus': 422,
                'stage': '第一關：CSV 內容檢核',
                'format': detected_format,
                'errorCount': 1,
                'errors': [err],
                'reasons': [err['summary']],
            }

        for idx, line in enumerate(lines, start=1):
            parts = line.split(',')
            if len(parts) != 7:
                errors.append(_make_error_item(idx, 'CSV', 'columns', f'欄位數量錯誤（預期 7 欄，實際 {len(parts)} 欄）'))
                continue
            mrn, name, dt, g, test_name, val, unit = parts
            row_has_err = False
            if not mrn.strip():
                errors.append(_make_error_item(idx, 'CSV', 'MRN', '病歷號（MRN）不可為空', name))
                row_has_err = True
            if g not in ('0', '1', ''):
                errors.append(_make_error_item(idx, 'CSV', 'Gender', f"性別代碼 '{g}' 異常（A 院僅允許 0、1 或空值）", name))
                row_has_err = True
            try:
                float(val)
            except ValueError:
                errors.append(_make_error_item(idx, 'CSV', 'Value', f"檢驗數值 '{val}' 非有效數字", name))
                row_has_err = True

            if row_has_err:
                continue

            try:
                rec = conv_a(line, f'EXT-{idx}')
                for field, msg in check_patient_resource(rec['patient']):
                    errors.append(_make_error_item(idx, 'Patient', field, msg, name))
                for field, msg in check_observation_resource(rec['observation']):
                    errors.append(_make_error_item(idx, 'Observation', field, msg, name))
                if not errors:
                    validated_patients.append({
                        'id': rec['patient']['id'],
                        'mrn': mrn,
                        'name': name,
                        'birthDate': rec['patient']['birthDate'],
                        'gender': rec['patient']['gender'],
                    })
            except Exception as e:
                errors.append(_make_error_item(idx, 'CSV', 'Date', f'日期格式解析失敗（須為 YYYY/MM/DD）：{e}', name))

        if errors:
            return {
                'uploadId': upload_id,
                'accepted': False,
                'httpStatus': 422,
                'stage': 'A 院 CSV 前置檢核未通過',
                'format': detected_format,
                'errorCount': len(errors),
                'errors': errors,
                'reasons': [e['summary'] for e in errors],
            }

        return {
            'uploadId': upload_id,
            'accepted': True,
            'httpStatus': 200,
            'stage': '兩關檢核全數通過，已核准放行',
            'format': detected_format,
            'patientCount': len(validated_patients),
            'patientSummary': validated_patients[0],
            'patients': validated_patients,
        }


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
                    'POST /api/validate-upload',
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

        if pathname == '/api/validate-upload':
            try:
                body = self.read_json_body()
                content = body.get('content', '')
                result = fail_fast_ingest(content)
                return self.send_json(result['httpStatus'], result)
            except Exception as e:
                err_uid = new_guid()
                err = _make_error_item(1, 'Request', 'body', str(e))
                return self.send_json(400, {
                    'uploadId': err_uid,
                    'accepted': False,
                    'httpStatus': 400,
                    'stage': '請求封包錯誤',
                    'errorCount': 1,
                    'errors': [err],
                    'reasons': [err['summary']],
                })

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
                    pt_guid = b['patient']['id']
                    b['extra'] = conv_extra_a(pt_guid, rx_lines_a[i], lab_lines_a[i])
                for i, b in enumerate(out_b):
                    pt_guid = b['patient']['id']
                    b['extra'] = conv_extra_b(pt_guid, json_b[i], fmt)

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
                        'id': p['id'],
                        'guid': pt['id'],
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
    print(f"TW Core FHIR 後端 API 已啟動（含前置攔截與 GUID 支援）")
    print(f"API 位址： http://localhost:{PORT}")
    print(f"==================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n伺服器已關閉。")
