import requests

BASE_URL = "http://192.168.1.4:8000"


def send_gate_entry(plate_number: str, slot_code: str) -> bool:
    payload = {"plate_number": plate_number, "slot_code": slot_code}
    try:
        resp = requests.post(f"{BASE_URL}/gate/entry", json=payload, timeout=4)
        print(f"[API ENTRY {slot_code}] {resp.status_code}: {resp.text}")
        return resp.status_code == 200
    except Exception as e:
        print(f"[API ENTRY {slot_code} ERROR]:", e)
        return False


def send_gate_exit(plate_number: str) -> bool:
    payload = {"plate_number": plate_number}
    try:
        resp = requests.post(f"{BASE_URL}/gate/exit", json=payload, timeout=4)
        print(f"[API EXIT {plate_number}] {resp.status_code}: {resp.text}")
        return resp.status_code == 200
    except Exception as e:
        print(f"[API EXIT {plate_number} ERROR]:", e)
        return False


def send_slot_status(slot_code: str, status: str) -> bool:
    payload = {"status": status}
    try:
        resp = requests.patch(f"{BASE_URL}/slots/{slot_code}", json=payload, timeout=4)
        print(f"[API SLOT {slot_code}] {resp.status_code}: {resp.text}")
        return resp.status_code == 200
    except Exception as e:
        print(f"[API SLOT {slot_code} ERROR]:", e)
        return False
