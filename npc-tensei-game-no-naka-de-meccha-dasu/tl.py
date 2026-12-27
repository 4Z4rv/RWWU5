import json, re, sys
from pathlib import Path

NL = '⤦'
LANG = Path(__file__).resolve().parent / 'lang.txt'
C = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':'))


def dump(d):
    # Giữ đúng định dạng file gốc của RPG Maker MV
    if isinstance(d, list):
        return '[\n' + ',\n'.join(C(x) for x in d) + '\n]'
    if 'events' in d:
        head = {k: v for k, v in d.items() if k not in ('data', 'events')}
        return ('{\n' + C(head)[1:-1] + ',\n"data":' + C(d['data'])
                + ',\n"events":' + dump(d['events']) + '\n}')
    return C(d)


def natkey(p):
    return [int(s) if s.isdigit() else s for s in re.split(r'(\d+)', p.name)]


def find_data(p):
    p = Path(p)
    for sub in ('data', 'www/data'):
        if (p / sub).is_dir():
            return p / sub
    return p


DB_FIELDS = ('name', 'nickname', 'description', 'profile',
             'message1', 'message2', 'message3', 'message4')
DB_FILES = ('Actors', 'Classes', 'Skills', 'Items', 'Weapons', 'Armors', 'Enemies', 'States')


class Collector:
    def __init__(self):
        self.slots = []   # (text, setter)
        self.lists = []   # mọi danh sách event command
        self.edits = {}   # id(cmd đầu nhóm) -> (nhóm, các dòng mới)

    def add_str(self, cont, key):
        v = cont[key]
        if isinstance(v, str) and v.strip():
            def setter(t, cont=cont, key=key):
                cont[key] = t.replace(NL, '\n')
            self.slots.append((v.replace('\r\n', '\n').replace('\n', NL), setter))

    def add_group(self, lst, grp):
        text = NL.join(c['parameters'][0] for c in grp)
        if not text.replace(NL, '').strip():
            return
        def setter(t, grp=grp):
            self.edits[id(grp[0])] = (grp, t.split(NL))
        self.slots.append((text, setter))

    def scan_list(self, lst):
        self.lists.append(lst)
        i = 0
        while i < len(lst):
            code = lst[i]['code']
            if code in (401, 405):
                j = i
                while j < len(lst) and lst[j]['code'] == code:
                    j += 1
                self.add_group(lst, lst[i:j])
                i = j
                continue
            if code == 102:
                for k in range(len(lst[i]['parameters'][0])):
                    self.add_str(lst[i]['parameters'][0], k)
            i += 1

    def finalize(self):
        skip = set()
        for grp, _ in self.edits.values():
            skip.update(id(c) for c in grp[1:])
        for lst in self.lists:
            if any(id(c) in self.edits for c in lst):
                new = []
                for c in lst:
                    if id(c) in skip:
                        continue
                    if id(c) in self.edits:
                        grp, lines = self.edits[id(c)]
                        for n, line in enumerate(lines):
                            if n < len(grp):
                                grp[n]['parameters'][0] = line
                                new.append(grp[n])
                            else:
                                new.append({'code': c['code'], 'indent': c['indent'],
                                            'parameters': [line]})
                    else:
                        new.append(c)
                lst[:] = new
            # đồng bộ nhãn lựa chọn (402) theo lệnh 102
            for i, c in enumerate(lst):
                if c['code'] != 102:
                    continue
                choices = c['parameters'][0]
                for q in range(i + 1, len(lst)):
                    d = lst[q]
                    if d['indent'] == c['indent'] and d['code'] == 404:
                        break
                    if d['indent'] == c['indent'] and d['code'] == 402:
                        k = d['parameters'][0]
                        if k < len(choices):
                            d['parameters'][1] = choices[k]


def load(data_dir):
    col = Collector()
    files = []  # (path, obj, text gốc)
    names = {p.stem: p for p in data_dir.glob('*.json')}

    def get(p):
        txt = open(p, encoding='utf-8', newline='').read()
        obj = json.loads(txt)
        files.append((p, obj, txt))
        return obj

    if 'System' in names:
        s = get(names['System'])
        for k in ('gameTitle', 'currencyUnit'):
            col.add_str(s, k)
        for k in ('armorTypes', 'elements', 'equipTypes', 'skillTypes', 'weaponTypes'):
            for i in range(len(s.get(k, []))):
                col.add_str(s[k], i)
        t = s.get('terms', {})
        for k in ('basic', 'commands', 'params'):
            for i in range(len(t.get(k, []))):
                col.add_str(t[k], i)
        for k in t.get('messages', {}):
            col.add_str(t['messages'], k)

    for n in DB_FILES:
        if n in names:
            for item in get(names[n]):
                if item:
                    for f in DB_FIELDS:
                        if f in item:
                            col.add_str(item, f)

    if 'Troops' in names:
        for tr in get(names['Troops']):
            if tr:
                for pg in tr['pages']:
                    col.scan_list(pg['list'])

    if 'CommonEvents' in names:
        for ev in get(names['CommonEvents']):
            if ev:
                col.scan_list(ev['list'])

    maps = sorted((p for p in data_dir.glob('Map*.json') if re.fullmatch(r'Map\d+', p.stem)),
                  key=natkey)
    for p in maps:
        m = get(p)
        col.add_str(m, 'displayName')
        for ev in m['events']:
            if ev:
                for pg in ev['pages']:
                    col.scan_list(pg['list'])
    return col, files


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in ('-e', '-i'):
        sys.exit('Dung: tl.py [path] -e | -i')
    data_dir = find_data(sys.argv[1])
    col, files = load(data_dir)

    if sys.argv[2] == '-e':
        out = [f'[{n}]{text}' for n, (text, _) in enumerate(col.slots, 1)]
        LANG.write_text('\n'.join(out) + '\n', encoding='utf-8', newline='')
        print(f'Da tach {len(out)} dong -> {LANG}')
        return

    tr = {}
    last = None
    for line in LANG.read_text(encoding='utf-8').splitlines():
        m = re.match(r'\[(\d+)\](.*)$', line)
        if m:
            last = int(m.group(1))
            tr[last] = m.group(2)
        elif line.strip() and last is not None:
            tr[last] += NL + line
    done = 0
    for n, (_, setter) in enumerate(col.slots, 1):
        if n in tr:
            setter(tr[n])
            done += 1
    col.finalize()
    for p, obj, txt in files:
        new = dump(obj)
        if new != txt:
            with open(p, 'w', encoding='utf-8', newline='') as f:
                f.write(new)
    print(f'Da nhap {done}/{len(col.slots)} dong')


main()