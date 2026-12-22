import hashlib
import secrets
import traceback
from datetime import datetime, timezone
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from database import get_db_connection
from pricing import calculate_parking_fee

app = FastAPI(title="PLATO Smart Parking API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_completed_session_status(cur) -> str:
    return "PAYMENT_PENDING"


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    pwd_hash = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()
    return f"{salt}${pwd_hash}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, pwd_hash = stored_hash.split("$")
        check_hash = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()
        return secrets.compare_digest(check_hash, pwd_hash)
    except ValueError:
        return False


class RegisterRequest(BaseModel):
    full_name: str
    email: str
    password: str
    plate_number: Optional[str] = None
    role: str = "DRIVER"


class LoginRequest(BaseModel):
    email: str
    password: str


class GateEntryRequest(BaseModel):
    plate_number: str
    slot_code: Optional[str] = None


class GateExitRequest(BaseModel):
    plate_number: str


class SlotUpdateRequest(BaseModel):
    status: str


class PaymentRequest(BaseModel):
    session_id: int
    payment_method: str = "CARD"


class PricingUpdateRequest(BaseModel):
    free_minutes: int
    hourly_rate: float
    quarter_rate: float
    half_rate: float


@app.get("/test-db")
def test_database():
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM slots ORDER BY id;")
            slots = cur.fetchall()
            cur.execute("SELECT * FROM pricing_rules WHERE is_active = TRUE;")
            pricing = cur.fetchone()
    return {"status": "connected", "slots": slots, "active_pricing": pricing}


@app.post("/auth/register")
def register_user(data: RegisterRequest):
    role = data.role.upper()
    if role not in ("DRIVER", "MANAGER"):
        raise HTTPException(status_code=400, detail="Role must be DRIVER or MANAGER")

    clean_plate = data.plate_number.strip().upper() if data.plate_number else None
    if role == "DRIVER" and not clean_plate:
        raise HTTPException(status_code=400, detail="Plate number is required for drivers")

    hashed_pw = hash_password(data.password)

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users (full_name, email, password_hash, plate_number, role)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING id, full_name, email, plate_number, role, created_at;
                    """,
                    (data.full_name.strip(), data.email.strip().lower(), hashed_pw, clean_plate, role)
                )
                new_user = cur.fetchone()
            conn.commit()
        return {"message": "Account created successfully", "user": new_user}
    except Exception as e:
        if "unique" in str(e).lower():
            raise HTTPException(status_code=409, detail="Email or plate number already registered")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/auth/login")
def login_user(data: LoginRequest):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, full_name, email, password_hash, plate_number, role FROM users WHERE email = %s;",
                (data.email.strip().lower(),)
            )
            user = cur.fetchone()

    if not user or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    user.pop("password_hash")
    return {"message": "Login successful", "user": user}


@app.get("/slots")
def get_all_slots():
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM slots ORDER BY id;")
            slots = cur.fetchall()
    free_count = sum(1 for s in slots if s["status"] == "FREE")
    busy_count = sum(1 for s in slots if s["status"] == "BUSY")
    return {
        "total_slots": len(slots),
        "free_slots": free_count,
        "busy_slots": busy_count,
        "slots": slots
    }


@app.patch("/slots/{slot_code}")
def update_slot_status(slot_code: str, data: SlotUpdateRequest):
    new_status = data.status.strip().upper()
    if new_status not in ("FREE", "BUSY"):
        raise HTTPException(status_code=400, detail="Status must be FREE or BUSY")

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE slots
                SET status = %s, updated_at = NOW()
                WHERE slot_code = %s
                RETURNING *;
                """,
                (new_status, slot_code.strip().upper())
            )
            updated = cur.fetchone()
        conn.commit()

    if not updated:
        raise HTTPException(status_code=404, detail="Slot not found")
    return {"message": f"Slot {updated['slot_code']} updated to {new_status}", "slot": updated}


@app.post("/gate/entry")
def vehicle_entry(data: GateEntryRequest):
    clean_plate = data.plate_number.strip().upper()

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM parking_sessions WHERE plate_number = %s AND status = 'ACTIVE';",
                (clean_plate,)
            )
            if cur.fetchone():
                raise HTTPException(status_code=409, detail="Vehicle already has an active parking session")

            cur.execute("SELECT id FROM users WHERE plate_number = %s;", (clean_plate,))
            user = cur.fetchone()
            user_id = user["id"] if user else None

            if data.slot_code:
                cur.execute("SELECT id, slot_code, status FROM slots WHERE slot_code = %s;", (data.slot_code.strip().upper(),))
            else:
                cur.execute("SELECT id, slot_code, status FROM slots WHERE status = 'FREE' ORDER BY id LIMIT 1;")
            slot = cur.fetchone()

            if not slot:
                raise HTTPException(status_code=400, detail="No available parking slots")
            if slot["status"] != "FREE":
                raise HTTPException(status_code=409, detail=f"Slot {slot['slot_code']} is already BUSY")

            cur.execute(
                """
                INSERT INTO parking_sessions (plate_number, slot_id, user_id, status)
                VALUES (%s, %s, %s, 'ACTIVE')
                RETURNING id, plate_number, slot_id, user_id, entry_time, status;
                """,
                (clean_plate, slot["id"], user_id)
            )
            session = cur.fetchone()

            cur.execute("UPDATE slots SET status = 'BUSY', updated_at = NOW() WHERE id = %s;", (slot["id"],))
        conn.commit()

    return {
        "message": "Gate opened - Entry recorded",
        "assigned_slot": slot["slot_code"],
        "slot_status": "BUSY",
        "session": session
    }


@app.post("/gate/exit")
def vehicle_exit(data: GateExitRequest):
    clean_plate = data.plate_number.strip().upper()
    now = datetime.now(timezone.utc)

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                closed_status = get_completed_session_status(cur)

                cur.execute(
                    """
                    SELECT ps.*, s.slot_code
                    FROM parking_sessions ps
                    LEFT JOIN slots s ON ps.slot_id = s.id
                    WHERE ps.plate_number = %s AND ps.status = 'ACTIVE'
                    ORDER BY ps.entry_time DESC LIMIT 1;
                    """,
                    (clean_plate,)
                )
                session = cur.fetchone()

                if not session:
                    raise HTTPException(status_code=404, detail="No active session found for this plate number")

                cur.execute("SELECT * FROM pricing_rules WHERE is_active = TRUE LIMIT 1;")
                rules = cur.fetchone()
                if not rules:
                    rules = {"free_minutes": 60, "hourly_rate": 10.0, "quarter_rate": 3.0, "half_rate": 5.0}

                fee_info = calculate_parking_fee(session["entry_time"], now, rules)

                cur.execute(
                    """
                    UPDATE parking_sessions
                    SET exit_time = %s,
                        duration_minutes = %s,
                        fee_amount = %s,
                        status = %s
                    WHERE id = %s
                    RETURNING *;
                    """,
                    (now, fee_info["total_minutes"], fee_info["amount"], closed_status, session["id"])
                )
                updated_session = cur.fetchone()

                if session["slot_id"]:
                    cur.execute("UPDATE slots SET status = 'FREE', updated_at = NOW() WHERE id = %s;", (session["slot_id"],))
            conn.commit()

        return {
            "message": "Exit recorded - Fee calculated",
            "slot_freed": session["slot_code"],
            "slot_status": "FREE",
            "billing": fee_info,
            "session": updated_session
        }
    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/sessions/active/{plate_number}")
def get_active_session(plate_number: str):
    clean_plate = plate_number.strip().upper()
    now = datetime.now(timezone.utc)

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT ps.*, s.slot_code, s.floor, s.zone
                FROM parking_sessions ps
                LEFT JOIN slots s ON ps.slot_id = s.id
                WHERE ps.plate_number = %s AND ps.status = 'ACTIVE'
                ORDER BY ps.entry_time DESC LIMIT 1;
                """,
                (clean_plate,)
            )
            session = cur.fetchone()

            if not session:
                return {"active": False, "message": "No active parking session"}

            cur.execute("SELECT * FROM pricing_rules WHERE is_active = TRUE LIMIT 1;")
            rules = cur.fetchone()

    live_fee = calculate_parking_fee(session["entry_time"], now, rules)
    return {"active": True, "session": session, "live_billing": live_fee}


@app.post("/payments/pay")
def pay_session(data: PaymentRequest):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM parking_sessions WHERE id = %s;", (data.session_id,))
            session = cur.fetchone()
            if not session:
                raise HTTPException(status_code=404, detail="Session not found")

            if session.get("fee_amount") is not None:
                amount = float(session["fee_amount"])
            else:
                cur.execute("SELECT * FROM pricing_rules WHERE is_active = TRUE LIMIT 1;")
                rules = cur.fetchone()
                end_time = session.get("exit_time") or datetime.now(timezone.utc)
                amount = calculate_parking_fee(session["entry_time"], end_time, rules)["amount"]

            qr_token = f"PLATO-PAY-{data.session_id}-{secrets.token_hex(4).upper()}"

            cur.execute(
                """
                INSERT INTO payments (session_id, qr_code_data, amount, payment_method, status, paid_at)
                VALUES (%s, %s, %s, %s, 'PAID', NOW())
                RETURNING *;
                """,
                (data.session_id, qr_token, amount, data.payment_method.strip().upper())
            )
            payment = cur.fetchone()

            cur.execute(
                "UPDATE parking_sessions SET status = 'PAID_CLOSED' WHERE id = %s;",
                (data.session_id,)
            )
        conn.commit()

    return {"message": "Payment successful", "payment": payment}


@app.get("/manager/stats")
def get_manager_stats():
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    COUNT(*) AS total_slots,
                    COUNT(*) FILTER (WHERE status = 'FREE') AS free_slots,
                    COUNT(*) FILTER (WHERE status = 'BUSY') AS busy_slots
                FROM slots;
                """
            )
            slot_stats = cur.fetchone()

            cur.execute("SELECT COALESCE(SUM(amount), 0) AS total_revenue, COUNT(*) AS total_payments FROM payments WHERE status = 'PAID';")
            revenue_stats = cur.fetchone()

            cur.execute("SELECT COUNT(*) AS active_sessions FROM parking_sessions WHERE status = 'ACTIVE';")
            session_stats = cur.fetchone()

    return {
        "slots": slot_stats,
        "revenue": revenue_stats,
        "active_sessions": session_stats["active_sessions"]
    }


@app.put("/manager/pricing")
def update_pricing_rules(data: PricingUpdateRequest):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE pricing_rules
                SET free_minutes = %s, hourly_rate = %s, quarter_rate = %s, half_rate = %s, updated_at = NOW()
                WHERE is_active = TRUE
                RETURNING *;
                """,
                (data.free_minutes, data.hourly_rate, data.quarter_rate, data.half_rate)
            )
            updated = cur.fetchone()
        conn.commit()

    return {"message": "Pricing rules updated", "pricing": updated}