"""RFID Student Attendance V3 IN/OUT: enrollment + live Microsoft Excel logging.
Windows, desktop Excel, Arduino Uno, pyserial, pywin32.
"""
import argparse
import json
import re
import sys
import time
from datetime import date, datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG = BASE.parent / "Data" / "students.json"
WORKBOOK = BASE.parent / "Data" / "Attendance.xlsx"
NAMES = ("ZIAD SALAH", "ZIAD MOHAMED", "HASSAN TAREK", "SAYED RAGAB", "MOHAMED WALID")
UID_RE = re.compile(r"(?:[0-9A-F]{8}|[0-9A-F]{14}|[0-9A-F]{20})\Z")


def parse_scan(line):
    parts = line.strip().split("|")
    if len(parts) != 3 or parts[0] != "SCAN":
        return None
    seq, uid = parts[1:]
    if not seq.isascii() or not seq.isdecimal() or len(seq) > 10:
        return None
    if not UID_RE.fullmatch(uid):
        return None
    return seq, uid


def reply(port, seq, status, count=0, name="-", out=0, inside="-"):
    port.write(f"RESULT|{seq}|{status}|{count}|{name}|{out}|{inside}\n".encode("ascii"))
    port.flush()


def next_scan(port):
    # Serial reads can return partial lines on timeout; keep incomplete bytes.
    pending = bytearray()
    while True:
        chunk = port.readline(128)
        if not chunk:
            continue
        pending.extend(chunk)
        if len(pending) > 256:
            pending.clear()
            continue
        if not pending.endswith(b"\n"):
            continue
        line = pending.decode("ascii", errors="replace").strip()
        pending.clear()
        scan = parse_scan(line)
        if scan:
            return scan
        if line:
            print(f"Arduino: {line}", flush=True)


def load_students(path=CONFIG):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or len(data) != len(NAMES):
        raise ValueError("students.json must contain exactly five students.")
    mapping = {}
    used_ids = set()
    for idx, student in enumerate(data, 1):
        if not isinstance(student, dict):
            raise ValueError(f"Student {idx} must be a JSON object.")
        raw_id = student.get("id")
        if type(raw_id) is int:
            student_id = raw_id
        elif isinstance(raw_id, str) and re.fullmatch(r"[0-9]{1,15}", raw_id):
            student_id = int(raw_id)
        else:
            raise ValueError(f"Student {idx}: id must be a positive numeric university ID.")
        if not 1 <= student_id <= 999999999999999 or student_id in used_ids:
            raise ValueError(f"Student {idx}: invalid or duplicate student ID.")
        name = student.get("name")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{0,15}", name):
            raise ValueError(f"Student {idx}: use an English name of up to 16 characters for the LCD.")
        uid = student.get("uid")
        if not isinstance(uid, str) or not UID_RE.fullmatch(uid) or uid in mapping:
            raise ValueError(f"Student {idx}: invalid or duplicate card UID in students.json.")
        used_ids.add(student_id)
        mapping[uid] = (student_id, name)
    return mapping


def save_students(students, path=CONFIG):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(students, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def enroll(port):
    ids = [v[0] for v in load_students().values()] if CONFIG.exists() else list(range(1,6))
    students = []
    used = set()
    print("\nENROLLMENT MODE: prepare ONLY the five team cards.", flush=True)
    print("No attendance is recorded during enrollment. Remove each card after scanning.")
    for idx, name in enumerate(NAMES, 1):
        print(f"\n[{idx}/5] Scan the card for {name}", flush=True)
        while True:
            seq, uid = next_scan(port)
            if uid in used:
                print("This card is already linked. Try a different card.", flush=True)
                reply(port, seq, "USED", len(used), name)
                continue
            students.append({"id": ids[idx-1], "name": name, "uid": uid})
            used.add(uid)
            if idx == len(NAMES):
                try:
                    save_students(students)
                except Exception:
                    reply(port, seq, "ERR")
                    raise
            print(f"Linked: {name} -> {uid}", flush=True)
            reply(port, seq, "ENROLL", idx, name)
            break
    print(f"\nAll five cards saved to {CONFIG.name}.")
    print("Now run: python attendance.py --port COM3", flush=True)
    time.sleep(2)


def excel_day(day):
    return (day - date(1899, 12, 30)).days


def excel_time(moment):
    return (moment.hour * 3600 + moment.minute * 60 + moment.second) / 86400


class ExcelLog:
    """Own Excel instance. Visible workbook, real Excel dates/times, save on each scan."""
    def __init__(self, path):
        import win32com.client
        self.app = win32com.client.DispatchEx("Excel.Application")
        self.book = None
        try:
            self.app.Visible = True
            self.app.DisplayAlerts = False
            self.book = self.app.Workbooks.Open(str(path), UpdateLinks=0, ReadOnly=False)
            if self.book.ReadOnly:
                raise RuntimeError("Attendance.xlsx is read-only. Close other copies of it first.")
            self.sheet = self.book.Worksheets("Attendance")

            self.sheet.Activate()
            self.app.Calculate()
        except Exception:
            self.close()
            raise

    def close(self):
        # All confirmed records were already saved. No unsaved changes on exit.
        try:
            if self.book is not None:
                self.book.Close(SaveChanges=False)
        except Exception:
            pass
        try:
            self.app.Quit()
        except Exception:
            pass


    def sync_roster(self, mapping):
        self.mapping = mapping
        self.events = {}

    def reset_session(self):
        folder = BASE / "Attendance_History"
        folder.mkdir(exist_ok=True)
        if self.sheet.Range("C7:C11").Value != ((None,),)*5:
            self.book.SaveCopyAs(str(folder / datetime.now().strftime("Session_%Y%m%d_%H%M%S_%f.xlsx")))
        self.commit({})

    def commit(self, events):
        rows = []
        for uid, (sid, name) in self.mapping.items():
            start, end = events.get(uid, (None, None))
            state = "Completed" if end else "Inside" if start else "Absent"
            rows.append((sid, name, stamp(start), stamp(end), state, uid))
        self.sheet.Range("A7:F11").Value2 = tuple(rows)
        self.app.Calculate()
        self.book.Save()
        self.events = events


def stamp(t):
    return excel_day(t.date()) + excel_time(t) if t else None


def groups(mapping, events):
    inside, done, absent = [], [], []
    for uid, (_, name) in mapping.items():
        target = absent if uid not in events else done if events[uid][1] else inside
        target.append(name)
    return inside, done, absent


def process_scan(port, log, mapping, seq, uid, moment):
    events = log.events.copy()
    name = mapping.get(uid, (0, "-"))[1]
    if uid not in mapping:
        status = "DENY"
    elif uid not in events:
        events[uid] = (moment, None)
        status = "IN"
    elif events[uid][1]:
        status = "DONE"
    elif (moment - events[uid][0]).total_seconds() < 10:
        status = "WAIT"
    else:
        events[uid] = (events[uid][0], moment)
        status = "OUT"
    if status in ("IN", "OUT"):
        try:
            log.commit(events)
        except Exception:
            reply(port, seq, "ERR")
            raise
    inside, done, absent = groups(mapping, events)
    reply(port, seq, status, len(events), name, len(done), ",".join(inside) or "-")
    print(f"{status} {name} | IN {len(events)} OUT {len(done)}")
    for label, names in zip(("Inside", "Completed", "Absent"), (inside, done, absent)):
        print(label, ", ".join(names) or "-")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM3", help="Arduino serial port (default COM3)")
    parser.add_argument("--enroll", action="store_true", help="Link exactly five cards to the five names")
    parser.add_argument("--replace", action="store_true", help="Allow replacing a previous enrollment; use with --enroll")
    args = parser.parse_args()
    if args.replace and not args.enroll:
        parser.error("--replace requires --enroll")
    if args.enroll and CONFIG.exists() and not args.replace:
        parser.error("students.json already exists. Use --enroll --replace only if you want to re-link all five cards.")
    if not args.enroll and not CONFIG.exists():
        parser.error("No cards enrolled. Run: python attendance.py --enroll --port COM3")
    if not args.enroll and not WORKBOOK.is_file():
        parser.error("Attendance.xlsx is missing. Extract the full project ZIP into one folder.")
    log = None
    try:
        import serial
        mapping = None if args.enroll else load_students()
        if not args.enroll:
            log = ExcelLog(WORKBOOK)
            log.sync_roster(mapping)
        print(f"Opening {args.port} at 9600 baud...", flush=True)
        with serial.Serial(args.port, 9600, timeout=1, write_timeout=2) as port:
            # Uno normally resets on opening the port. Let setup finish.
            time.sleep(3)
            port.reset_input_buffer()
            if args.enroll:
                enroll(port)
            else:
                # Reset only after the serial port has opened successfully.
                # Enrollment never resets the attendance workbook.
                log.reset_session()
                port.reset_input_buffer()
                print(f"\nLIVE ATTENDANCE | {len(mapping)} registered cards | Ctrl+C to stop", flush=True)
                print("Excel is open. Keep it open through this script; do not edit/close it while scanning.", flush=True)
                while True:
                    seq, uid = next_scan(port)
                    moment = datetime.now()  # local PC clock, at receipt of the scan
                    process_scan(port, log, mapping, seq, uid, moment)
    except KeyboardInterrupt:
        print("\nStopped. All confirmed records are saved.", flush=True)
    except Exception as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        print("Check USB/COM port, close Arduino Serial Monitor, install dependencies and desktop Excel.", file=sys.stderr)
        return 1
    finally:
        if log is not None:
            log.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
