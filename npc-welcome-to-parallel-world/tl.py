#!/usr/bin/env python3
"""tl.py [path] -e   tách text cần dịch ra lang.txt (cạnh tl.py)
   tl.py [path] -i   nhập lang.txt (đã dịch) ngược lại vào các file json

[path] là thư mục chứa các file json của game (hoặc thư mục game có data/ hoặc www/data/).
"""
import json
import re
import sys
from pathlib import Path

NL = "⤦"
LANG = Path(__file__).resolve().parent / "lang.txt"

# file cơ sở dữ liệu -> các trường cần dịch
DB_FIELDS = {
    "Actors": ("name", "nickname", "profile"),
    "Classes": ("name",),
    "Enemies": ("name",),
    "Items": ("name", "description"),
    "Skills": ("name", "description", "message1", "message2"),
    "Weapons": ("name", "description"),
    "Armors": ("name", "description"),
    "States": ("name", "message1", "message2", "message3", "message4"),
}
SYSTEM_LISTS = ("elements", "skillTypes", "weaponTypes", "armorTypes", "equipTypes")


def find_data_dir(p):
    p = Path(p)
    for c in (p, p / "data", p / "www" / "data"):
        if c.is_dir() and (c / "System.json").exists():
            return c
    sys.exit(f"Không tìm thấy System.json trong: {p}")


# ---------------------------------------------------------------- walker
# fn(text) -> text mới. Dùng chung cho -e và -i nên thứ tự id luôn khớp nhau.

def tr(fn, s):
    if not isinstance(s, str) or not s.strip():
        return s
    out = fn(s.replace("\r\n", "\n").replace("\n", NL))
    return out.replace(NL, "\n") if isinstance(out, str) else s


def walk_list(fn, cmds):
    out = []
    choices = {}  # indent -> danh sách lựa chọn của lệnh 102 gần nhất
    i = 0
    while i < len(cmds):
        c = cmds[i]
        code = c.get("code")
        if code in (401, 405):
            j = i
            while j < len(cmds) and cmds[j].get("code") == code and cmds[j].get("indent") == c.get("indent"):
                j += 1
            run = cmds[i:j]
            text = NL.join(str(r["parameters"][0]).replace("\r\n", NL).replace("\n", NL) for r in run)
            if text.strip():
                new = fn(text)
                if new != text:
                    for line in new.split(NL):
                        out.append({"code": code, "indent": c["indent"], "parameters": [line]})
                    i = j
                    continue
            out.extend(run)
            i = j
            continue
        if code == 102:
            ch = c["parameters"][0]
            c["parameters"][0] = [tr(fn, x) for x in ch]
            choices[c.get("indent")] = c["parameters"][0]
        elif code == 402:
            ch = choices.get(c.get("indent"))
            idx = c["parameters"][0]
            if ch is not None and 0 <= idx < len(ch):
                c["parameters"][1] = ch[idx]
        out.append(c)
        i += 1
    cmds[:] = out


def walk_pages(fn, pages):
    for pg in pages or []:
        walk_list(fn, pg["list"])


def walk_file(fn, name, data):
    if name == "System":
        data["gameTitle"] = tr(fn, data.get("gameTitle"))
        data["currencyUnit"] = tr(fn, data.get("currencyUnit"))
        for k in SYSTEM_LISTS:
            data[k] = [tr(fn, x) for x in data.get(k, [])]
        t = data.get("terms", {})
        for k in ("basic", "commands", "params"):
            t[k] = [tr(fn, x) for x in t.get(k, [])]
        msgs = t.get("messages", {})
        for k in list(msgs):
            msgs[k] = tr(fn, msgs[k])
    elif name in DB_FIELDS:
        for it in data:
            if it:
                for f in DB_FIELDS[name]:
                    if f in it:
                        it[f] = tr(fn, it[f])
    elif name == "CommonEvents":
        for it in data:
            if it:
                walk_list(fn, it["list"])
    elif name == "Troops":
        for it in data:
            if it:
                walk_pages(fn, it["pages"])
    elif re.fullmatch(r"Map\d+", name):
        data["displayName"] = tr(fn, data.get("displayName"))
        for ev in data.get("events", []):
            if ev:
                walk_pages(fn, ev["pages"])


def targets(d):
    names = ["System", *DB_FIELDS, "CommonEvents", "Troops"]
    maps = sorted(p.stem for p in d.glob("Map*.json") if re.fullmatch(r"Map\d+", p.stem))
    return [n for n in names + maps if (d / f"{n}.json").exists()]


def load(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


# ---------------------------------------------------------------- export / import
def export(d):
    texts = []

    def fn(s):
        texts.append(s)
        return s

    for n in targets(d):
        walk_file(fn, n, load(d / f"{n}.json"))
    LANG.write_text("\n".join(f"[{i}] {t}" for i, t in enumerate(texts, 1)) + "\n", encoding="utf-8")
    print(f"Đã ghi {len(texts)} mục -> {LANG}")


def parse_lang():
    if not LANG.exists():
        sys.exit(f"Không thấy {LANG}")
    entries, last = {}, None
    for line in LANG.read_text(encoding="utf-8-sig").splitlines():
        m = re.match(r"\[(\d+)\] ?(.*)$", line)
        if m:
            last = int(m.group(1))
            entries[last] = m.group(2)
        elif line.strip() and last is not None:  # dòng không có id -> gộp vào dòng trước
            entries[last] += NL + line
    return entries


def import_(d):
    entries = parse_lang()
    counter = [0]
    used = set()
    missing = []

    def fn(s):
        counter[0] += 1
        k = counter[0]
        used.add(k)
        t = entries.get(k)
        if t is None or not t.strip():
            missing.append(k)
            return s
        return t

    changed = 0
    for n in targets(d):
        p = d / f"{n}.json"
        data = load(p)
        before = json.dumps(data, ensure_ascii=False, sort_keys=True)
        walk_file(fn, n, data)
        if json.dumps(data, ensure_ascii=False, sort_keys=True) != before:
            p.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            changed += 1
    extra = sorted(set(entries) - used)
    print(f"Đã nhập {counter[0] - len(missing)}/{counter[0]} mục, ghi {changed} file")
    if missing:
        print("Thiếu/rỗng (giữ nguyên bản gốc), id:", missing[:30], "..." if len(missing) > 30 else "")
    if extra:
        print("Id thừa không dùng:", extra[:30], "..." if len(extra) > 30 else "")


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in ("-e", "-i"):
        sys.exit("Dùng: tl.py [path] -e | -i")
    d = find_data_dir(sys.argv[1])
    (export if sys.argv[2] == "-e" else import_)(d)


if __name__ == "__main__":
    main()