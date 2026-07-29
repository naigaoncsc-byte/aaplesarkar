from dotenv import load_dotenv
from pathlib import Path

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

import os
import io
import uuid
import logging
import bcrypt
import jwt
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any

from fastapi import FastAPI, APIRouter, HTTPException, Depends, Request, Response
from fastapi.responses import StreamingResponse
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr, ConfigDict
from openpyxl import Workbook

# ---------- Setup ----------
mongo_url = os.environ["MONGO_URL"]
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ["DB_NAME"]]

JWT_SECRET = os.environ["JWT_SECRET"]
JWT_ALGO = "HS256"
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:3000")

app = FastAPI(title="SHREE SAMARTH CONSULTANCY CRM")
api = APIRouter(prefix="/api")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("crm")

# ---------- Modules & Actions ----------
MODULES = [
    "Dashboard", "Daily Status", "Service Reconciliation", "Daily Assigned Service",
    "Daily Login Service", "Daily In/Out", "Service", "Receipt", "Customer",
    "Agent", "MIS Report", "Service Report", "Staff Report", "Bank Transactions",
    "Collection Health", "Change Assigned Operator", "Change Status", "Urgent Work",
    "Attendance", "Notice",
    "Payment Types", "Company", "Role Permission", "User",
]
ACTIONS = ["view", "add", "edit", "delete", "print", "message", "email", "deliver", "import"]

def default_permissions() -> Dict[str, Dict[str, bool]]:
    return {m: {a: False for a in ACTIONS} for m in MODULES}

# ---------- Helpers ----------
def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

def new_id() -> str:
    return str(uuid.uuid4())

def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()

def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except Exception:
        return False

def create_access_token(user_id: str, email: str, role: str, branch_id: Optional[str] = None) -> str:
    payload = {
        "sub": user_id, "email": email, "role": role,
        "branch_id": branch_id,
        "exp": datetime.now(timezone.utc) + timedelta(hours=12),
        "type": "access",
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)

def clean_doc(doc: dict) -> dict:
    if not doc:
        return doc
    doc.pop("_id", None)
    doc.pop("password_hash", None)
    return doc

async def get_current_user(request: Request) -> dict:
    token = request.cookies.get("access_token")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

    role = payload.get("role")
    if role == "branch":
        branch = await db.branches.find_one({"id": payload["sub"]})
        if not branch:
            raise HTTPException(status_code=401, detail="Branch not found")
        b = clean_doc(branch)
        b["role"] = "branch"
        b["branch_id"] = b["id"]
        return b
    user = await db.users.find_one({"id": payload["sub"]})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    u = clean_doc(user)
    u["branch_id"] = payload.get("branch_id")
    return u

def branch_scope_query(user: dict, query: Dict[str, Any]) -> Dict[str, Any]:
    """If current session is a branch, restrict query to that branch."""
    if user.get("role") == "branch" and user.get("id"):
        query["branch_id"] = user["id"]
    return query

def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    return user

# ---------- Pydantic models ----------
class LoginBody(BaseModel):
    email: EmailStr
    password: str

class ChangePasswordBody(BaseModel):
    current_password: str
    new_password: str

class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: str = "staff"  # admin | manager | field_executive | staff
    phone: Optional[str] = ""
    active: bool = True

class UserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    password: Optional[str] = None
    role: Optional[str] = None
    phone: Optional[str] = None
    active: Optional[bool] = None

class Customer(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=new_id)
    account: str
    mobile: Optional[str] = ""
    gst: Optional[str] = ""
    pan: Optional[str] = ""
    fssai: Optional[str] = ""
    cin: Optional[str] = ""
    email: Optional[str] = ""
    owner: Optional[str] = ""
    display_name: Optional[str] = ""
    address: Optional[str] = ""
    active: bool = True
    created_at: str = Field(default_factory=now_iso)

class Agent(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=new_id)
    name: str
    mobile: Optional[str] = ""
    email: Optional[str] = ""
    commission_pct: float = 0.0
    active: bool = True
    created_at: str = Field(default_factory=now_iso)

class Service(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=new_id)
    name: str
    code: Optional[str] = ""
    rate: float = 0.0
    sac_code: Optional[str] = ""
    active: bool = True
    created_at: str = Field(default_factory=now_iso)

class Branch(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=new_id)
    name: str
    code: Optional[str] = ""
    address: Optional[str] = ""
    phone: Optional[str] = ""
    email: Optional[str] = ""
    working_hours: Optional[str] = "Monday to Saturday, 10:00 AM to 8:00 PM (Sunday Closed)"
    active: bool = True
    created_at: str = Field(default_factory=now_iso)

class BranchCreate(BaseModel):
    name: str
    code: Optional[str] = ""
    address: Optional[str] = ""
    phone: Optional[str] = ""
    email: Optional[EmailStr] = None
    password: Optional[str] = None
    working_hours: Optional[str] = None
    active: bool = True

class BranchUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[EmailStr] = None
    password: Optional[str] = None
    working_hours: Optional[str] = None
    active: Optional[bool] = None

class PaymentType(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=new_id)
    payment_type: str
    code: Optional[str] = ""
    abbreviation: Optional[str] = ""
    sort_order: int = 0
    active: bool = True
    created_at: str = Field(default_factory=now_iso)

class Receipt(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=new_id)
    doc_no: Optional[str] = ""
    doc_date: str = Field(default_factory=lambda: datetime.now(timezone.utc).date().isoformat())
    type: str = "Service"  # Service | Receipt
    application_id: Optional[str] = ""
    service_id: Optional[str] = ""
    service_name: Optional[str] = ""
    customer_id: Optional[str] = ""
    customer_name: Optional[str] = ""
    mobile: Optional[str] = ""
    agent_id: Optional[str] = ""
    agent_name: Optional[str] = ""
    payment_type: Optional[str] = ""
    amount: float = 0.0           # Total service amount
    fee: float = 0.0              # Service fee/charge
    advance: float = 0.0          # Advance received
    paid_amount: float = 0.0      # Amount paid this transaction
    balance: float = 0.0          # Remaining balance
    completion_date: Optional[str] = ""
    cur_500: int = 0
    cur_200: int = 0
    cur_100: int = 0
    cur_50: int = 0
    remark_1: Optional[str] = ""
    remark_2: Optional[str] = ""
    remark_3: Optional[str] = ""
    remark: Optional[str] = ""    # legacy
    status: Optional[str] = "Pending"  # Pending | In Progress | Completed | Delivered
    in_progress_date: Optional[str] = ""  # ISO date stamped on first transition to In Progress
    completed_date: Optional[str] = ""    # ISO date stamped on first transition to Completed
    delivered_date: Optional[str] = ""    # ISO date stamped on first transition to Delivered
    active: bool = True
    is_urgent: bool = False       # Marks receipts the customer wants done on priority
    urgent_reason: Optional[str] = ""  # Why the customer flagged this as urgent
    document_pending_cleared: bool = False  # Staff/branch acknowledges the pending doc has been resolved
    reminder_cleared: bool = False  # Staff/branch dismissed this from Pending Reminders widget
    collector_name: Optional[str] = ""      # Person who collected the service on delivery (locked after save)
    collector_saved_at: Optional[str] = ""  # ISO timestamp when collector_name was first saved
    collector_saved_by: Optional[str] = ""  # User who recorded the collector
    operator: Optional[str] = ""      # Worker (does the service)
    supervisor: Optional[str] = ""    # Supervisor (collects & manages)
    branch_id: Optional[str] = ""
    branch_name: Optional[str] = ""
    created_at: str = Field(default_factory=now_iso)

class DailyStatus(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=new_id)
    date: str = Field(default_factory=lambda: datetime.now(timezone.utc).date().isoformat())
    operator: Optional[str] = ""
    total_receipts: int = 0
    cash_amount: float = 0.0
    online_amount: float = 0.0
    total_amount: float = 0.0
    remark: Optional[str] = ""
    created_at: str = Field(default_factory=now_iso)

class Company(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = "company"
    company: str = "SHREE SAMARTH CONSULTANCY"
    code: Optional[str] = ""
    active: str = "ACTIVE"
    gst_no: Optional[str] = ""
    sac_code: Optional[str] = ""
    fssai_code: Optional[str] = ""
    owner: Optional[str] = ""
    email: Optional[str] = ""
    phone: Optional[str] = ""
    mobile: Optional[str] = ""
    bank_account_name: Optional[str] = ""
    bank_account_no: Optional[str] = ""
    bank_name: Optional[str] = ""
    bank_ifsc: Optional[str] = ""
    bank_branch: Optional[str] = ""
    description: Optional[str] = ""
    bill_company_name: Optional[str] = ""
    address: Optional[str] = ""
    working_hours: Optional[str] = "Monday to Saturday, 10:00 AM to 8:00 PM (Sunday Closed)"

# ---------- Generic CRUD helper ----------
async def list_col(col: str, q: Optional[str] = None, search_fields: Optional[List[str]] = None):
    query = {}
    if q and search_fields:
        query = {"$or": [{f: {"$regex": q, "$options": "i"}} for f in search_fields]}
    docs = await db[col].find(query).sort("created_at", -1).to_list(length=None)
    return [clean_doc(d) for d in docs]

async def get_col(col: str, item_id: str):
    doc = await db[col].find_one({"id": item_id})
    if not doc:
        raise HTTPException(404, "Not found")
    return clean_doc(doc)

async def insert_col(col: str, obj: BaseModel):
    doc = obj.model_dump()
    await db[col].insert_one(doc.copy())
    return doc

async def update_col(col: str, item_id: str, data: dict):
    data = {k: v for k, v in data.items() if v is not None}
    result = await db[col].update_one({"id": item_id}, {"$set": data})
    if result.matched_count == 0:
        raise HTTPException(404, "Not found")
    doc = await db[col].find_one({"id": item_id})
    return clean_doc(doc)

async def delete_col(col: str, item_id: str):
    result = await db[col].delete_one({"id": item_id})
    if result.deleted_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}

# ---------- AUTH ROUTES ----------
async def _open_login_session(entity_id: str, name: str, role: str, email: str, branch_id: Optional[str] = None) -> str:
    sid = new_id()
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat()
    await db.login_sessions.insert_one({
        "id": sid,
        "user_id": entity_id,
        "user_name": name or email,
        "user_email": email,
        "user_role": role,
        "branch_id": branch_id or "",
        "login_at": now_iso(),
        "last_active_at": now_iso(),
        "logout_at": None,
        "duration_seconds": 0,
        "date": today,
    })
    # Auto-mark attendance as PRESENT for today (only if no manual record exists yet)
    existing = await db.attendance.find_one({"user_id": entity_id, "date": today})
    if not existing:
        await db.attendance.insert_one({
            "id": new_id(),
            "user_id": entity_id,
            "user_name": name or email,
            "user_email": email,
            "user_role": role,
            "branch_id": branch_id or "",
            "date": today,
            "status": "present",
            "source": "auto",
            "reason": "",
            "marked_by": "system (auto-login)",
            "marked_at": now_iso(),
            "created_at": now_iso(),
        })
    return sid

@api.post("/auth/login")
async def login(body: LoginBody, response: Response):
    email = body.email.lower().strip()
    # First: check regular users
    user = await db.users.find_one({"email": email})
    if user and verify_password(body.password, user.get("password_hash", "")):
        if not user.get("active", True):
            raise HTTPException(status_code=403, detail="Account disabled")
        token = create_access_token(user["id"], user["email"], user["role"])
        response.set_cookie("access_token", value=token, httponly=True, secure=True, samesite="none", max_age=12 * 3600, path="/")
        sid = await _open_login_session(user["id"], user.get("name") or user["email"], user["role"], user["email"])
        u = clean_doc(user)
        u["session_id"] = sid
        return {"token": token, "user": u, "session_id": sid}
    # Then: check branch logins
    branch = await db.branches.find_one({"email": email})
    if branch and verify_password(body.password, branch.get("password_hash", "")):
        if not branch.get("active", True):
            raise HTTPException(status_code=403, detail="Branch disabled")
        token = create_access_token(branch["id"], branch["email"], "branch", branch_id=branch["id"])
        response.set_cookie("access_token", value=token, httponly=True, secure=True, samesite="none", max_age=12 * 3600, path="/")
        sid = await _open_login_session(branch["id"], branch.get("name") or "Branch", "branch", branch["email"], branch_id=branch["id"])
        b = clean_doc(branch)
        b["role"] = "branch"
        b["name"] = b.get("name", "Branch")
        b["branch_id"] = b["id"]
        b["session_id"] = sid
        return {"token": token, "user": b, "session_id": sid}
    raise HTTPException(status_code=401, detail="Invalid email or password")

@api.post("/auth/change-password")
async def change_password(body: ChangePasswordBody, user: dict = Depends(get_current_user)):
    if len(body.new_password) < 6:
        raise HTTPException(status_code=400, detail="New password must be at least 6 characters")
    # Look up in users first, then branches
    doc = await db.users.find_one({"id": user["id"]})
    coll = db.users
    if not doc:
        doc = await db.branches.find_one({"id": user["id"]})
        coll = db.branches
    if not doc:
        raise HTTPException(status_code=404, detail="Account not found")
    if not verify_password(body.current_password, doc.get("password_hash", "")):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    await coll.update_one({"id": user["id"]}, {"$set": {"password_hash": hash_password(body.new_password)}})
    return {"ok": True}

@api.post("/auth/logout")
async def logout(request: Request, response: Response, user: Optional[dict] = None):
    # Try to close latest open session for this user
    try:
        payload_user = await get_current_user(request)
    except Exception:
        payload_user = None
    if payload_user:
        sess = await db.login_sessions.find_one(
            {"user_id": payload_user["id"], "logout_at": None},
            sort=[("login_at", -1)],
        )
        if sess:
            now_dt = datetime.now(timezone.utc)
            try:
                login_dt = datetime.fromisoformat(sess["login_at"])
                dur = int((now_dt - login_dt).total_seconds())
            except Exception:
                dur = 0
            await db.login_sessions.update_one(
                {"id": sess["id"]},
                {"$set": {"logout_at": now_dt.isoformat(), "duration_seconds": max(0, dur), "last_active_at": now_dt.isoformat()}},
            )
    response.delete_cookie("access_token", path="/")
    return {"ok": True}

@api.post("/auth/heartbeat")
async def auth_heartbeat(user: dict = Depends(get_current_user)):
    """Update last_active_at on the most recent open session to keep the duration
    accurate if user closes tab without logging out."""
    sess = await db.login_sessions.find_one(
        {"user_id": user["id"], "logout_at": None},
        sort=[("login_at", -1)],
    )
    now_dt = datetime.now(timezone.utc)
    if not sess:
        # Recreate a session if none open (e.g. after backend restart)
        await _open_login_session(
            user["id"], user.get("name") or user.get("email") or "",
            user.get("role") or "staff", user.get("email") or "",
            branch_id=user.get("branch_id"),
        )
        return {"ok": True, "recreated": True}
    try:
        login_dt = datetime.fromisoformat(sess["login_at"])
        dur = int((now_dt - login_dt).total_seconds())
    except Exception:
        dur = sess.get("duration_seconds") or 0
    await db.login_sessions.update_one(
        {"id": sess["id"]},
        {"$set": {"last_active_at": now_dt.isoformat(), "duration_seconds": max(0, dur)}},
    )
    return {"ok": True}

# ---------- SERVICE REPORT (branch-wise, service-wise counts) ----------
@api.get("/reports/service-summary")
async def service_summary_report(
    rng: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    branch_id: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    df, dt = _range_dates(rng or "Custom", date_from, date_to)
    query: Dict[str, Any] = {"doc_date": {"$gte": df, "$lte": dt}, "type": {"$ne": "Receipt"}}
    if branch_id and branch_id != "all":
        query["branch_id"] = branch_id
    query = branch_scope_query(user, query)

    docs = await db.receipts.find(query).to_list(length=None)
    from collections import defaultdict
    groups = defaultdict(lambda: {"total": 0, "pending": 0, "in_progress": 0, "completed": 0, "delivered": 0})
    for d in docs:
        branch = d.get("branch_name") or "—"
        service = d.get("service_name") or "—"
        status = (d.get("status") or "Pending").strip()
        g = groups[(branch, service)]
        g["total"] += 1
        if status == "Pending": g["pending"] += 1
        elif status == "In Progress": g["in_progress"] += 1
        elif status == "Completed": g["completed"] += 1
        elif status == "Delivered": g["delivered"] += 1

    rows = []
    for (branch, service), g in groups.items():
        rows.append({
            "branch_name": branch, "service_name": service,
            "total": g["total"], "pending": g["pending"], "in_progress": g["in_progress"],
            "completed": g["completed"], "delivered": g["delivered"],
        })
    rows.sort(key=lambda r: (r["branch_name"], -r["total"]))

    totals = {
        "total": sum(r["total"] for r in rows),
        "pending": sum(r["pending"] for r in rows),
        "in_progress": sum(r["in_progress"] for r in rows),
        "completed": sum(r["completed"] for r in rows),
        "delivered": sum(r["delivered"] for r in rows),
    }
    return {"range": {"from": df, "to": dt}, "rows": rows, "totals": totals}

@api.get("/export-pdf/service-summary")
async def export_service_summary_pdf(
    rng: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    branch_id: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    res = await service_summary_report(rng=rng, date_from=date_from, date_to=date_to, branch_id=branch_id, user=user)
    headers_row = ["Branch", "Service Name", "Total", "Pending", "In Progress", "Completed", "Delivered"]
    rows = [[r["branch_name"], r["service_name"], r["total"], r["pending"], r["in_progress"], r["completed"], r["delivered"]] for r in res["rows"]]
    df, dt = res["range"]["from"], res["range"]["to"]
    subtitle = (
        f"Range: {df} to {dt}  •  Branch: {branch_id or 'All'}  •  "
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}  •  Records: {len(rows)}"
    )
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=18, textColor=colors.black)
    sub = ParagraphStyle("sub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#333333"))
    story = [Paragraph("SHREE SAMARTH CONSULTANCY — Service Report", h1), Paragraph(subtitle, sub), Spacer(1, 8)]
    totals_row = ["TOTALS", "", res["totals"]["total"], res["totals"]["pending"], res["totals"]["in_progress"], res["totals"]["completed"], res["totals"]["delivered"]]
    data = [headers_row] + [[str(c) if c is not None else "" for c in r] for r in rows] + [[str(c) for c in totals_row]]
    last = len(data) - 1
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.black),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTSIZE", (0,0), (-1,-1), 9),
        ("BOTTOMPADDING", (0,0), (-1,0), 6),
        ("TOPPADDING", (0,0), (-1,0), 6),
        ("GRID", (0,0), (-1,-1), 0.25, colors.HexColor("#999999")),
        ("ROWBACKGROUNDS", (0,1), (-1,-2), [colors.white, colors.HexColor("#F2F2F2")]),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("ALIGN", (2,0), (-1,-1), "CENTER"),
        ("BACKGROUND", (0, last), (-1, last), colors.HexColor("#DDDDDD")),
        ("FONTNAME", (0, last), (-1, last), "Helvetica-Bold"),
        ("LINEABOVE", (0, last), (-1, last), 1.2, colors.black),
    ]))
    story.append(table)
    doc.build(story)
    buf.seek(0)
    filename = f"service-report-{df}_to_{dt}.pdf"
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})

@api.get("/export/service-summary")
async def export_service_summary_excel(
    rng: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    branch_id: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    res = await service_summary_report(rng=rng, date_from=date_from, date_to=date_to, branch_id=branch_id, user=user)
    headers_row = ["Branch", "Service Name", "Total", "Pending", "In Progress", "Completed", "Delivered"]
    rows = [[r["branch_name"], r["service_name"], r["total"], r["pending"], r["in_progress"], r["completed"], r["delivered"]] for r in res["rows"]]
    rows.append(["TOTALS", "", res["totals"]["total"], res["totals"]["pending"], res["totals"]["in_progress"], res["totals"]["completed"], res["totals"]["delivered"]])
    xlsx = _write_xlsx("service-summary", headers_row, rows)
    df, dt = res["range"]["from"], res["range"]["to"]
    filename = f"service-report-{df}_to_{dt}.xlsx"
    return StreamingResponse(
        io.BytesIO(xlsx),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

# ---------- STAFF REPORT (staff-wise, service-wise counts) ----------
@api.get("/reports/staff-summary")
async def staff_summary_report(
    rng: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    branch_id: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    df, dt = _range_dates(rng or "Custom", date_from, date_to)
    query: Dict[str, Any] = {"doc_date": {"$gte": df, "$lte": dt}, "type": {"$ne": "Receipt"}}
    if branch_id and branch_id != "all":
        query["branch_id"] = branch_id
    query = branch_scope_query(user, query)

    docs = await db.receipts.find(query).to_list(length=None)
    from collections import defaultdict
    groups = defaultdict(lambda: {"total": 0, "pending": 0, "in_progress": 0, "completed": 0, "delivered": 0})
    for d in docs:
        # 'operator' field == Assigned To (the staff member who does the work)
        staff = d.get("operator") or "— Unassigned —"
        service = d.get("service_name") or "—"
        status = (d.get("status") or "Pending").strip()
        g = groups[(staff, service)]
        g["total"] += 1
        if status == "Pending": g["pending"] += 1
        elif status == "In Progress": g["in_progress"] += 1
        elif status == "Completed": g["completed"] += 1
        elif status == "Delivered": g["delivered"] += 1

    rows = []
    for (staff, service), g in groups.items():
        rows.append({
            "staff_name": staff, "service_name": service,
            "total": g["total"], "pending": g["pending"], "in_progress": g["in_progress"],
            "completed": g["completed"], "delivered": g["delivered"],
        })
    rows.sort(key=lambda r: (r["staff_name"], -r["total"]))

    totals = {
        "total": sum(r["total"] for r in rows),
        "pending": sum(r["pending"] for r in rows),
        "in_progress": sum(r["in_progress"] for r in rows),
        "completed": sum(r["completed"] for r in rows),
        "delivered": sum(r["delivered"] for r in rows),
    }
    return {"range": {"from": df, "to": dt}, "rows": rows, "totals": totals}

def _staff_report_data(res, headers_row):
    rows = [[r["staff_name"], r["service_name"], r["total"], r["pending"], r["in_progress"], r["completed"], r["delivered"]] for r in res["rows"]]
    rows.append(["TOTALS", "", res["totals"]["total"], res["totals"]["pending"], res["totals"]["in_progress"], res["totals"]["completed"], res["totals"]["delivered"]])
    return rows

@api.get("/export-pdf/staff-summary")
async def export_staff_summary_pdf(
    rng: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    branch_id: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    res = await staff_summary_report(rng=rng, date_from=date_from, date_to=date_to, branch_id=branch_id, user=user)
    headers_row = ["Staff (Assigned To)", "Service Name", "Total Assigned", "Pending", "In Progress", "Completed", "Delivered"]
    data_rows = _staff_report_data(res, headers_row)
    df, dt = res["range"]["from"], res["range"]["to"]
    subtitle = (
        f"Range: {df} to {dt}  •  Branch: {branch_id or 'All'}  •  "
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}  •  Records: {len(res['rows'])}"
    )
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=18, textColor=colors.black)
    sub = ParagraphStyle("sub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#333333"))
    story = [Paragraph("SHREE SAMARTH CONSULTANCY — Staff Report", h1), Paragraph(subtitle, sub), Spacer(1, 8)]
    data = [headers_row] + [[str(c) if c is not None else "" for c in r] for r in data_rows]
    last = len(data) - 1
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.black),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTSIZE", (0,0), (-1,-1), 9),
        ("BOTTOMPADDING", (0,0), (-1,0), 6),
        ("TOPPADDING", (0,0), (-1,0), 6),
        ("GRID", (0,0), (-1,-1), 0.25, colors.HexColor("#999999")),
        ("ROWBACKGROUNDS", (0,1), (-1,-2), [colors.white, colors.HexColor("#F2F2F2")]),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("ALIGN", (2,0), (-1,-1), "CENTER"),
        ("BACKGROUND", (0, last), (-1, last), colors.HexColor("#DDDDDD")),
        ("FONTNAME", (0, last), (-1, last), "Helvetica-Bold"),
        ("LINEABOVE", (0, last), (-1, last), 1.2, colors.black),
    ]))
    story.append(table)
    doc.build(story)
    buf.seek(0)
    filename = f"staff-report-{df}_to_{dt}.pdf"
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})

@api.get("/export/staff-summary")
async def export_staff_summary_excel(
    rng: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    branch_id: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    res = await staff_summary_report(rng=rng, date_from=date_from, date_to=date_to, branch_id=branch_id, user=user)
    headers_row = ["Staff (Assigned To)", "Service Name", "Total Assigned", "Pending", "In Progress", "Completed", "Delivered"]
    rows = _staff_report_data(res, headers_row)
    xlsx = _write_xlsx("staff-summary", headers_row, rows)
    df, dt = res["range"]["from"], res["range"]["to"]
    filename = f"staff-report-{df}_to_{dt}.xlsx"
    return StreamingResponse(
        io.BytesIO(xlsx),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@api.get("/reports/login-hours")
async def login_hours_report(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    """Aggregated login duration per user per day. Admin & manager only."""
    if user.get("role") not in ("admin", "manager", "branch"):
        raise HTTPException(status_code=403, detail="Admin/Manager/Branch only")
    today = datetime.now(timezone.utc).date()
    df = date_from or today.isoformat()
    dt = date_to or today.isoformat()

    q: Dict[str, Any] = {"date": {"$gte": df, "$lte": dt}}
    # Branch users only see their own branch sessions
    if user.get("role") == "branch":
        q["branch_id"] = user.get("id")

    sessions = await db.login_sessions.find(q).sort("login_at", -1).to_list(5000)

    # Live-compute duration for still-open sessions
    now_dt = datetime.now(timezone.utc)
    def _dur(s):
        if s.get("logout_at"):
            return int(s.get("duration_seconds") or 0)
        try:
            return max(0, int((now_dt - datetime.fromisoformat(s["login_at"])).total_seconds()))
        except Exception:
            return int(s.get("duration_seconds") or 0)

    # Group by user + date
    from collections import defaultdict
    buckets = defaultdict(lambda: {"seconds": 0, "sessions": 0, "user_name": "", "user_email": "", "user_role": "", "branch_id": "", "date": "", "first_login": None, "last_active": None, "still_online": False})
    for s in sessions:
        key = (s.get("user_id"), s.get("date"))
        b = buckets[key]
        b["seconds"] += _dur(s)
        b["sessions"] += 1
        b["user_name"] = s.get("user_name") or s.get("user_email") or ""
        b["user_email"] = s.get("user_email") or ""
        b["user_role"] = s.get("user_role") or ""
        b["branch_id"] = s.get("branch_id") or ""
        b["date"] = s.get("date") or ""
        # first login (min)
        if b["first_login"] is None or (s.get("login_at") and s["login_at"] < b["first_login"]):
            b["first_login"] = s.get("login_at")
        # last active (max)
        la = s.get("last_active_at") or s.get("logout_at") or s.get("login_at")
        if b["last_active"] is None or (la and la > b["last_active"]):
            b["last_active"] = la
        if not s.get("logout_at"):
            b["still_online"] = True

    rows = []
    for (uid, dt_key), v in buckets.items():
        rows.append({
            "user_id": uid,
            "date": v["date"],
            "user_name": v["user_name"],
            "user_email": v["user_email"],
            "user_role": v["user_role"],
            "branch_id": v["branch_id"],
            "total_seconds": v["seconds"],
            "total_hours": round(v["seconds"] / 3600.0, 2),
            "sessions": v["sessions"],
            "first_login": v["first_login"],
            "last_active": v["last_active"],
            "still_online": v["still_online"],
        })
    rows.sort(key=lambda x: (x["date"], -x["total_seconds"]))
    return {"range": {"from": df, "to": dt}, "rows": rows}

@api.get("/export/login-hours")
async def export_login_hours(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    """Excel export of login-hours report — HR attendance sheet."""
    res = await login_hours_report(date_from=date_from, date_to=date_to, user=user)
    headers_row = ["Date", "Staff Name", "Email", "Role", "Sessions", "First Login", "Last Active", "Total Time (H:MM)", "Total Seconds", "Status"]
    def _fmt_dur(s):
        s = int(s or 0)
        h = s // 3600; m = (s % 3600) // 60
        return f"{h}:{m:02d}"
    def _fmt_time(iso):
        if not iso: return ""
        try:
            return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%H:%M")
        except Exception:
            return iso[:16]
    rows = []
    for r in res.get("rows", []):
        rows.append([
            r.get("date", ""),
            r.get("user_name", ""),
            r.get("user_email", ""),
            (r.get("user_role", "") or "").replace("_", " ").title(),
            r.get("sessions", 0),
            _fmt_time(r.get("first_login")),
            _fmt_time(r.get("last_active")),
            _fmt_dur(r.get("total_seconds", 0)),
            int(r.get("total_seconds", 0)),
            "ONLINE" if r.get("still_online") else "OFFLINE",
        ])
    # Add a TOTALS row
    total_secs = sum(int(r.get("total_seconds", 0)) for r in res.get("rows", []))
    rows.append(["TOTALS", "", "", "", "", "", "", _fmt_dur(total_secs), total_secs, ""])
    xlsx = _write_xlsx("login-hours", headers_row, rows)
    df = date_from or datetime.now(timezone.utc).date().isoformat()
    dt = date_to or datetime.now(timezone.utc).date().isoformat()
    filename = f"login-hours-{df}_to_{dt}.xlsx"
    return StreamingResponse(
        io.BytesIO(xlsx),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ---------- RECEIPT PDF ----------
def _short_doc_no(doc_no: str) -> str:
    """Return the bill/doc number as a 7-digit zero-padded string.
    'CSC/2026/0020' -> '0000020'  |  'CSC/R/2026/9' -> '0000009'  |  '20' -> '0000020'"""
    if not doc_no:
        return "-"
    import re
    parts = str(doc_no).split("/")
    last = parts[-1] if parts else str(doc_no)
    m = re.search(r"\d+", last)
    return (m.group(0) if m else last).zfill(7)

@api.get("/receipts/{item_id}/pdf")
async def receipt_pdf(item_id: str, user: dict = Depends(get_current_user)):
    """Generate a printable receipt PDF sized for A4 half-page (A5)."""
    from reportlab.lib.pagesizes import A5
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

    doc = await db.receipts.find_one({"id": item_id})
    if not doc:
        raise HTTPException(404, "Receipt not found")
    r = clean_doc(doc)

    # Branch scope: branch user can only download their own
    if user.get("role") == "branch" and r.get("branch_id") and r.get("branch_id") != user.get("id"):
        raise HTTPException(403, "Not permitted")

    # Resolve issuer: prefer receipt's branch → fallback to logged-in user's branch → fallback to company
    issuer = None
    branch_id = r.get("branch_id") or (user.get("id") if user.get("role") == "branch" else user.get("branch_id"))
    if branch_id:
        b = await db.branches.find_one({"id": branch_id})
        if b:
            b = clean_doc(b)
            issuer = {
                "name": b.get("name") or "",
                "phone": b.get("phone") or b.get("mobile") or "",
                "email": b.get("email") or "",
                "address": b.get("address") or "",
                "working_hours": b.get("working_hours") or "",
            }
    if not issuer:
        c = await db.company.find_one({"id": "company"})
        if c:
            c = clean_doc(c)
            issuer = {
                "name": c.get("company") or "SHREE SAMARTH CONSULTANCY",
                "phone": c.get("mobile") or c.get("phone") or "",
                "email": c.get("email") or "",
                "address": c.get("address") or "",
                "working_hours": c.get("working_hours") or "",
            }
    issuer = issuer or {"name": "SHREE SAMARTH CONSULTANCY", "phone": "", "email": "", "address": "", "working_hours": ""}

    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=A5, leftMargin=10*mm, rightMargin=10*mm, topMargin=8*mm, bottomMargin=8*mm)
    styles = getSampleStyleSheet()
    brand_name  = ParagraphStyle("bn", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=17, alignment=TA_CENTER, textColor=colors.HexColor("#0A1124"), spaceAfter=1, leading=19)
    brand_addr  = ParagraphStyle("ba", parent=styles["Normal"],   fontName="Helvetica",       fontSize=8.5, alignment=TA_CENTER, textColor=colors.HexColor("#334155"), spaceAfter=1, leading=11)
    brand_meta  = ParagraphStyle("bm", parent=styles["Normal"],   fontName="Helvetica-Bold",  fontSize=9, alignment=TA_CENTER, textColor=colors.HexColor("#186A65"), spaceAfter=1, leading=11)
    receipt_tag = ParagraphStyle("rt", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=10, alignment=TA_CENTER, textColor=colors.white, spaceAfter=0, leading=12)
    small       = ParagraphStyle("sm", parent=styles["Normal"],   fontName="Helvetica",       fontSize=7.5, textColor=colors.HexColor("#64748B"), alignment=TA_CENTER, leading=9)

    story = []

    # -------- Logo (top of receipt) --------
    logo_path = os.path.join(os.path.dirname(__file__), "assets", "logo.png")
    if os.path.exists(logo_path):
        try:
            from reportlab.platypus import Image as RLImage
            from reportlab.lib.utils import ImageReader
            img_reader = ImageReader(logo_path)
            iw, ih = img_reader.getSize()
            target_w = 22 * mm
            target_h = target_w * (ih / iw) if iw else target_w
            logo = RLImage(logo_path, width=target_w, height=target_h)
            logo.hAlign = "CENTER"
            story.append(logo)
            story.append(Spacer(1, 1*mm))
        except Exception:
            pass

    # -------- Branch header (auto-picked) --------
    story.append(Paragraph(issuer["name"].upper(), brand_name))
    if issuer.get("address"):
        story.append(Paragraph(issuer["address"], brand_addr))
    meta_line = []
    if issuer.get("phone"):   meta_line.append(f"Mobile: {issuer['phone']}")
    if issuer.get("email"):   meta_line.append(issuer["email"])
    if meta_line:
        story.append(Paragraph("  |  ".join(meta_line), brand_meta))
    if issuer.get("working_hours"):
        story.append(Paragraph(f"Working Hours: {issuer['working_hours']}", brand_addr))
    story.append(Spacer(1, 2*mm))

    # Payment Receipt banner
    banner = Table([[Paragraph("RECEIPT", receipt_tag)]], colWidths=[128*mm])
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), colors.HexColor("#186A65")),
        ("TOPPADDING", (0,0), (-1,-1), 4),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4),
    ]))
    story.append(banner)
    story.append(Spacer(1, 3*mm))

    # -------- Receipt / customer / service block --------
    short_no = _short_doc_no(r.get("doc_no"))
    info_data = [
        ["Receipt No",     short_no,                              "Date",   r.get("doc_date") or "-"],
        ["Customer Name",  r.get("customer_name") or "-",         "Mobile", r.get("mobile") or "-"],
        ["Service",        r.get("service_name") or "-",          "",       ""],
    ]
    if r.get("application_id"):
        info_data.append(["Application ID", r.get("application_id"), "", ""])
    tbl = Table(info_data, colWidths=[26*mm, 45*mm, 20*mm, 37*mm])
    tbl.setStyle(TableStyle([
        ("FONTNAME", (0,0), (-1,-1), "Helvetica"),
        ("FONTSIZE", (0,0), (-1,-1), 9),
        ("TEXTCOLOR", (0,0), (0,-1), colors.HexColor("#64748B")),
        ("TEXTCOLOR", (2,0), (2,-1), colors.HexColor("#64748B")),
        ("FONTNAME", (1,0), (1,-1), "Helvetica-Bold"),
        ("FONTNAME", (3,0), (3,-1), "Helvetica-Bold"),
        ("FONTSIZE", (1,0), (1,0), 12),
        ("TEXTCOLOR", (1,0), (1,0), colors.HexColor("#B45309")),
        # Merge service row across all 4 cols
        ("SPAN", (1,2), (3,2)),
        ("BOTTOMPADDING", (0,0), (-1,-1), 5),
        ("TOPPADDING", (0,0), (-1,-1), 5),
        ("BOX", (0,0), (-1,-1), 0.5, colors.HexColor("#CBD5E1")),
        ("INNERGRID", (0,0), (-1,-1), 0.3, colors.HexColor("#E2E8F0")),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 4*mm))

    # -------- Footer --------
    story.append(Paragraph("Note: Documents/certificates/cards will not be issued without providing this receipt.", small))
    story.append(Paragraph("Office Hours: Mon to Sun, 10:00 AM to 8:00 PM", small))
    story.append(Spacer(1, 2*mm))

    # -------- Our Services Directory (same page — compact 2-column) --------
    # Try to register a Unicode-capable font (DejaVu Sans) for the icons.
    # Falls back to Helvetica if unavailable.
    icon_font = "Helvetica-Bold"
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        _font_paths = [
            os.path.join(os.path.dirname(__file__), "assets", "fonts", "DejaVuSans-Bold.ttf"),
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        for _p in _font_paths:
            if os.path.exists(_p):
                if "IconFont" not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont("IconFont", _p))
                icon_font = "IconFont"
                break
    except Exception:
        pass

    cat_head   = ParagraphStyle("ch",  parent=styles["Normal"],   fontName=icon_font,          fontSize=8.5, alignment=TA_CENTER, textColor=colors.white, spaceAfter=0, leading=10)
    cat_phone  = ParagraphStyle("cp",  parent=styles["Normal"],   fontName=icon_font,          fontSize=7, alignment=TA_CENTER, textColor=colors.HexColor("#B45309"), spaceAfter=1, leading=8.5)
    svc_item   = ParagraphStyle("si",  parent=styles["Normal"],   fontName="Helvetica",        fontSize=6.5, textColor=colors.HexColor("#0F172A"), leading=8)
    svc_item_bold = ParagraphStyle("sib", parent=styles["Normal"], fontName=icon_font,         fontSize=6.5, textColor=colors.HexColor("#0F5132"), leading=8)
    website    = ParagraphStyle("web", parent=styles["Normal"],   fontName=icon_font,          fontSize=8, alignment=TA_CENTER, textColor=colors.HexColor("#186A65"), spaceBefore=2, leading=10)

    legal_services = [
        ("Sale Agreement", False), ("Registered Rent Agreement", False),
        ("Partnership Deed", False), ("Gift Deed", False),
        ("Release Deed", False), ("Will Deed", False),
        ("Power of Attorney", False), ("Notice of Intimation (NOI)", False),
        ("Newspaper Notification", False), ("Income Tax Return (ITR) Filing", False),
        ("Trust Registration", False), ("Society Registration", False),
        ("\u2713 Home Visit Service Available", True),
    ]
    property_services = [
        ("Residential & Commercial Property", False),
        ("Property Documentation Guidance", False),
        ("Sale", False), ("Purchase", False), ("Rent", False),
        ("Flat", False), ("Shop", False), ("Plot", False),
        ("Property Valuation", False),
        ("Legal Verification of Property", False),
        ("Site Visit & Consultation", False),
        ("End-to-End Property Support", False),
        ("\u2713 Home Visit Service Available", True),
    ]

    def _column(title_icon, title, phone, items, header_color):
        cells = [
            [Paragraph(f"{title_icon} {title}", cat_head)],
            [Paragraph(f"\u260E Contact: {phone}", cat_phone)],
        ]
        for text, is_bold in items:
            style = svc_item_bold if is_bold else svc_item
            prefix = "" if is_bold else "\u2022 "
            cells.append([Paragraph(f"{prefix}{text}", style)])
        col = Table(cells, colWidths=[63*mm])
        col.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (0,0), colors.HexColor(header_color)),
            ("TOPPADDING", (0,0), (0,0), 2.5),
            ("BOTTOMPADDING", (0,0), (0,0), 2.5),
            ("BACKGROUND", (0,1), (0,1), colors.HexColor("#F1F5F9")),
            ("TOPPADDING", (0,1), (0,1), 1.5),
            ("BOTTOMPADDING", (0,1), (0,1), 1.5),
            ("BOX", (0,0), (-1,-1), 0.4, colors.HexColor("#CBD5E1")),
            ("INNERGRID", (0,0), (-1,-1), 0.2, colors.HexColor("#E2E8F0")),
            ("LEFTPADDING", (0,2), (0,-1), 3),
            ("RIGHTPADDING", (0,2), (0,-1), 3),
            ("TOPPADDING", (0,2), (0,-1), 0.8),
            ("BOTTOMPADDING", (0,2), (0,-1), 0.8),
            ("VALIGN", (0,0), (-1,-1), "TOP"),
        ]))
        return col

    dir_row = Table(
        [[
            _column("\u2696", "LEGAL SERVICES", "9209463396", legal_services, "#0A1124"),
            _column("\u2302", "PROPERTY CONSULTANT", "9833852433", property_services, "#B45309"),
        ]],
        colWidths=[64*mm, 64*mm],
    )
    dir_row.setStyle(TableStyle([
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING", (0,0), (-1,-1), 1),
        ("RIGHTPADDING", (0,0), (-1,-1), 1),
        ("TOPPADDING", (0,0), (-1,-1), 0),
        ("BOTTOMPADDING", (0,0), (-1,-1), 0),
    ]))
    story.append(dir_row)
    story.append(Paragraph("\u2318 Website: www.sconsultancy.in  |  Thank you for choosing " + issuer["name"], website))

    pdf.build(story)
    buf.seek(0)
    filename = f"Receipt-{short_no}.pdf"
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

@api.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return user

# ---------- USER / STAFF ROUTES ----------
@api.get("/users")
async def list_users(user: dict = Depends(get_current_user)):
    docs = await db.users.find({}).sort("created_at", -1).to_list(500)
    return [clean_doc(d) for d in docs]

@api.post("/users")
async def create_user(body: UserCreate, user: dict = Depends(require_admin)):
    email = body.email.lower().strip()
    if await db.users.find_one({"email": email}):
        raise HTTPException(400, "Email already exists")
    # Apply role template permissions if defined
    perms = default_permissions()
    if body.role in ROLE_TEMPLATES:
        tpl = await db.role_templates.find_one({"role": body.role})
        if tpl and tpl.get("permissions"):
            perms = tpl["permissions"]
    if body.role == "admin":
        perms = {m: {a: True for a in ACTIONS} for m in MODULES}
    doc = {
        "id": new_id(),
        "name": body.name,
        "email": email,
        "role": body.role,
        "phone": body.phone or "",
        "active": body.active,
        "password_hash": hash_password(body.password),
        "permissions": perms,
        "created_at": now_iso(),
    }
    await db.users.insert_one(doc.copy())
    return clean_doc(doc)

@api.put("/users/{user_id}")
async def update_user(user_id: str, body: UserUpdate, admin: dict = Depends(require_admin)):
    data = body.model_dump(exclude_none=True)
    if "email" in data:
        data["email"] = data["email"].lower().strip()
    if "password" in data:
        data["password_hash"] = hash_password(data.pop("password"))
    result = await db.users.update_one({"id": user_id}, {"$set": data})
    if result.matched_count == 0:
        raise HTTPException(404, "User not found")
    doc = await db.users.find_one({"id": user_id})
    return clean_doc(doc)

@api.delete("/users/{user_id}")
async def delete_user(user_id: str, admin: dict = Depends(require_admin)):
    if user_id == admin["id"]:
        raise HTTPException(400, "Cannot delete yourself")
    r = await db.users.delete_one({"id": user_id})
    if r.deleted_count == 0:
        raise HTTPException(404, "User not found")
    return {"ok": True}

@api.get("/users/{user_id}/permissions")
async def get_permissions(user_id: str, admin: dict = Depends(require_admin)):
    doc = await db.users.find_one({"id": user_id})
    if not doc:
        raise HTTPException(404, "User not found")
    return {"permissions": doc.get("permissions") or default_permissions(), "modules": MODULES, "actions": ACTIONS}

@api.put("/users/{user_id}/permissions")
async def set_permissions(user_id: str, body: Dict[str, Any], admin: dict = Depends(require_admin)):
    perms = body.get("permissions") or {}
    r = await db.users.update_one({"id": user_id}, {"$set": {"permissions": perms}})
    if r.matched_count == 0:
        raise HTTPException(404, "User not found")
    return {"ok": True}

@api.get("/permissions/schema")
async def permissions_schema(user: dict = Depends(get_current_user)):
    return {"modules": MODULES, "actions": ACTIONS}

# ---------- ROLE TEMPLATES ----------
ROLE_TEMPLATES = ["manager", "field_executive", "staff"]

@api.get("/role-templates/{role}/permissions")
async def get_role_template(role: str, admin: dict = Depends(require_admin)):
    if role not in ROLE_TEMPLATES:
        raise HTTPException(400, "Unknown role")
    doc = await db.role_templates.find_one({"role": role})
    perms = (doc or {}).get("permissions") or default_permissions()
    return {"permissions": perms, "modules": MODULES, "actions": ACTIONS}

@api.put("/role-templates/{role}/permissions")
async def set_role_template(role: str, body: Dict[str, Any], admin: dict = Depends(require_admin)):
    if role not in ROLE_TEMPLATES:
        raise HTTPException(400, "Unknown role")
    perms = body.get("permissions") or {}
    apply_to_existing = bool(body.get("apply_to_existing"))
    await db.role_templates.update_one({"role": role}, {"$set": {"role": role, "permissions": perms}}, upsert=True)
    updated = 0
    if apply_to_existing:
        res = await db.users.update_many({"role": role}, {"$set": {"permissions": perms}})
        updated = res.modified_count
    return {"ok": True, "updated_users": updated}

# ---------- CUSTOMER ----------
@api.get("/customers")
async def list_customers(q: Optional[str] = None, user: dict = Depends(get_current_user)):
    return await list_col("customers", q, ["account", "mobile", "email", "display_name", "gst", "pan"])

@api.post("/customers")
async def create_customer(body: Customer, user: dict = Depends(get_current_user)):
    return await insert_col("customers", body)

@api.put("/customers/{item_id}")
async def update_customer(item_id: str, body: Customer, user: dict = Depends(get_current_user)):
    return await update_col("customers", item_id, body.model_dump(exclude={"id"}))

@api.delete("/customers/{item_id}")
async def delete_customer(item_id: str, user: dict = Depends(get_current_user)):
    return await delete_col("customers", item_id)

# ---------- AGENT ----------
@api.get("/agents")
async def list_agents(q: Optional[str] = None, user: dict = Depends(get_current_user)):
    return await list_col("agents", q, ["name", "mobile", "email"])

@api.post("/agents")
async def create_agent(body: Agent, user: dict = Depends(get_current_user)):
    return await insert_col("agents", body)

@api.put("/agents/{item_id}")
async def update_agent(item_id: str, body: Agent, user: dict = Depends(get_current_user)):
    return await update_col("agents", item_id, body.model_dump(exclude={"id"}))

@api.delete("/agents/{item_id}")
async def delete_agent(item_id: str, user: dict = Depends(get_current_user)):
    return await delete_col("agents", item_id)

# ---------- SERVICE ----------
@api.get("/services")
async def list_services(q: Optional[str] = None, user: dict = Depends(get_current_user)):
    return await list_col("services", q, ["name", "code", "sac_code"])

@api.post("/services")
async def create_service(body: Service, user: dict = Depends(get_current_user)):
    return await insert_col("services", body)

@api.put("/services/{item_id}")
async def update_service(item_id: str, body: Service, user: dict = Depends(get_current_user)):
    return await update_col("services", item_id, body.model_dump(exclude={"id"}))

@api.delete("/services/{item_id}")
async def delete_service(item_id: str, user: dict = Depends(get_current_user)):
    return await delete_col("services", item_id)

# ---------- PAYMENT TYPE ----------
@api.get("/payment-types")
async def list_ptypes(user: dict = Depends(get_current_user)):
    return await list_col("payment_types")

@api.post("/payment-types")
async def create_ptype(body: PaymentType, user: dict = Depends(get_current_user)):
    return await insert_col("payment_types", body)

@api.put("/payment-types/{item_id}")
async def update_ptype(item_id: str, body: PaymentType, user: dict = Depends(get_current_user)):
    return await update_col("payment_types", item_id, body.model_dump(exclude={"id"}))

@api.delete("/payment-types/{item_id}")
async def delete_ptype(item_id: str, user: dict = Depends(get_current_user)):
    return await delete_col("payment_types", item_id)

# ---------- BRANCH ----------
@api.get("/branches")
async def list_branches(user: dict = Depends(get_current_user)):
    docs = await db.branches.find({}).sort("created_at", -1).to_list(500)
    result = []
    for d in docs:
        cleaned = clean_doc(d)
        cleaned.pop("password_hash", None)
        result.append(cleaned)
    return result

@api.post("/branches")
async def create_branch(body: BranchCreate, user: dict = Depends(require_admin)):
    email = (body.email or "").lower().strip() if body.email else ""
    if email and await db.branches.find_one({"email": email}):
        raise HTTPException(400, "Branch email already exists")
    if email and await db.users.find_one({"email": email}):
        raise HTTPException(400, "Email already used by a staff user")
    doc = {
        "id": new_id(),
        "name": body.name,
        "code": body.code or "",
        "address": body.address or "",
        "phone": body.phone or "",
        "email": email,
        "active": body.active,
        "permissions": default_permissions(),
        "created_at": now_iso(),
    }
    if body.password:
        doc["password_hash"] = hash_password(body.password)
    await db.branches.insert_one(doc.copy())
    out = clean_doc(doc)
    out.pop("password_hash", None)
    return out

@api.put("/branches/{item_id}")
async def update_branch(item_id: str, body: BranchUpdate, user: dict = Depends(require_admin)):
    data = body.model_dump(exclude_none=True)
    if "email" in data:
        data["email"] = (data["email"] or "").lower().strip()
    if "password" in data:
        pw = data.pop("password")
        if pw:
            data["password_hash"] = hash_password(pw)
    result = await db.branches.update_one({"id": item_id}, {"$set": data})
    if result.matched_count == 0:
        raise HTTPException(404, "Branch not found")
    doc = await db.branches.find_one({"id": item_id})
    out = clean_doc(doc)
    out.pop("password_hash", None)
    return out

@api.delete("/branches/{item_id}")
async def delete_branch(item_id: str, user: dict = Depends(require_admin)):
    result = await db.branches.delete_one({"id": item_id})
    if result.deleted_count == 0:
        raise HTTPException(404, "Branch not found")
    return {"ok": True}

@api.get("/branches/{item_id}/permissions")
async def get_branch_permissions(item_id: str, admin: dict = Depends(require_admin)):
    doc = await db.branches.find_one({"id": item_id})
    if not doc:
        raise HTTPException(404, "Branch not found")
    return {"permissions": doc.get("permissions") or default_permissions(), "modules": MODULES, "actions": ACTIONS}

@api.put("/branches/{item_id}/permissions")
async def set_branch_permissions(item_id: str, body: Dict[str, Any], admin: dict = Depends(require_admin)):
    perms = body.get("permissions") or {}
    r = await db.branches.update_one({"id": item_id}, {"$set": {"permissions": perms}})
    if r.matched_count == 0:
        raise HTTPException(404, "Branch not found")
    return {"ok": True}

# ---------- RECEIPT ----------
async def _next_doc_no() -> str:
    count = await db.receipts.count_documents({})
    return f"CSC/{datetime.now().year}/{count + 1:04d}"

@api.get("/receipts")
async def list_receipts(q: Optional[str] = None, user: dict = Depends(get_current_user)):
    query: Dict[str, Any] = {}
    if q:
        query["$or"] = [{f: {"$regex": q, "$options": "i"}} for f in ["doc_no", "customer_name", "service_name", "agent_name", "mobile"]]
    query = branch_scope_query(user, query)
    docs = await db.receipts.find(query).sort("created_at", -1).to_list(length=None)
    return [clean_doc(d) for d in docs]

async def _upsert_customer_from_receipt(receipt: Receipt, user: dict):
    """Auto-create/update a customer whenever a receipt is saved with a name + mobile.
    Match precedence: mobile > account name. Silently ignored if either is missing."""
    name = (receipt.customer_name or "").strip()
    mobile = (receipt.mobile or "").strip()
    if not name or not mobile:
        return
    existing = await db.customers.find_one({"mobile": mobile})
    if not existing and name:
        existing = await db.customers.find_one({"account": name})
    if existing:
        # Only patch missing fields; don't overwrite an existing name/mobile
        update = {}
        if not existing.get("account"): update["account"] = name
        if not existing.get("mobile"): update["mobile"] = mobile
        if update:
            await db.customers.update_one({"id": existing["id"]}, {"$set": update})
    else:
        cust = Customer(account=name, mobile=mobile, active=True)
        await insert_col("customers", cust)

@api.post("/receipts")
async def create_receipt(body: Receipt, user: dict = Depends(get_current_user)):
    if not body.doc_no:
        body.doc_no = await _next_doc_no()
    if not body.operator:
        body.operator = user.get("name") or user.get("email")
    if user.get("role") == "branch":
        body.branch_id = user["id"]
        body.branch_name = user.get("name") or ""
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
    stamp_date = body.doc_date or today
    if body.status == "Delivered":
        if not body.in_progress_date: body.in_progress_date = stamp_date
        if not body.completed_date:   body.completed_date = stamp_date
        if not body.delivered_date:   body.delivered_date = stamp_date
    elif body.status == "Completed":
        if not body.in_progress_date: body.in_progress_date = stamp_date
        if not body.completed_date:   body.completed_date = stamp_date
    elif body.status == "In Progress":
        if not body.in_progress_date: body.in_progress_date = stamp_date
    if (body.collector_name or "").strip() and not body.collector_saved_at:
        body.collector_saved_at = now_iso()
        body.collector_saved_by = user.get("name") or user.get("email")
    result = await insert_col("receipts", body)
    await _upsert_customer_from_receipt(body, user)
    return result

@api.put("/receipts/{item_id}")
async def update_receipt(item_id: str, body: Receipt, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin" and not user_has_perm(user, "Receipt", "edit"):
        raise HTTPException(status_code=403, detail="Not permitted to edit receipts")
    """Update a receipt with three safeguards:
    1. Auto-stamp `in_progress_date` / `completed_date` / `delivered_date` on first status transition (IST) — cascades when moving directly to a later status (e.g. Delivered also fills In Progress + Completed if empty).
    2. Once `collector_name` is set, it is locked — only admin/branch may overwrite it.
    3. `collector_saved_at` / `collector_saved_by` stamped on first save."""
    existing = await db.receipts.find_one({"id": item_id})
    if not existing:
        raise HTTPException(404, "Receipt not found")
    data = body.model_dump(exclude={"id"})
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
    now = now_iso()
    new_status = data.get("status")
    stamp_date = data.get("doc_date") or today
    if new_status == "Delivered":
        if not existing.get("in_progress_date"): data["in_progress_date"] = stamp_date
        if not existing.get("completed_date"):   data["completed_date"]   = stamp_date
        if not existing.get("delivered_date"):   data["delivered_date"]   = stamp_date
    elif new_status == "Completed":
        if not existing.get("in_progress_date"): data["in_progress_date"] = stamp_date
        if not existing.get("completed_date"):   data["completed_date"]   = stamp_date
    elif new_status == "In Progress" and not existing.get("in_progress_date"):
        data["in_progress_date"] = stamp_date
    for f in ("in_progress_date", "completed_date", "delivered_date"):
        if existing.get(f) and not data.get(f):
            data[f] = existing[f]
    # Collector-name lock — once saved, non-admin/branch cannot overwrite
    existing_collector = (existing.get("collector_name") or "").strip()
    incoming_collector = (data.get("collector_name") or "").strip()
    is_admin_role = user.get("role") in ("admin", "branch")
    if existing_collector and existing_collector != incoming_collector and not is_admin_role:
        data["collector_name"] = existing_collector
        data["collector_saved_at"] = existing.get("collector_saved_at") or ""
        data["collector_saved_by"] = existing.get("collector_saved_by") or ""
    elif incoming_collector and not existing_collector:
        data["collector_saved_at"] = now
        data["collector_saved_by"] = user.get("name") or user.get("email")
    elif existing_collector and incoming_collector == existing_collector:
        data["collector_saved_at"] = existing.get("collector_saved_at") or ""
        data["collector_saved_by"] = existing.get("collector_saved_by") or ""
    result = await update_col("receipts", item_id, data)
    # Auto-upsert customer from any updated name/mobile
    await _upsert_customer_from_receipt(body, user)
    # Auto-close linked follow-up when balance hits 0
    try:
        await _sync_followup_status_from_receipt(item_id)
    except Exception:
        pass
    return result

@api.delete("/receipts/{item_id}")
async def delete_receipt(item_id: str, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin" and not user_has_perm(user, "Receipt", "delete"):
        raise HTTPException(status_code=403, detail="Not permitted to delete receipts")
    return await delete_col("receipts", item_id)

# ---------- DAILY STATUS ----------
@api.get("/daily-status")
async def list_ds(user: dict = Depends(get_current_user)):
    return await list_col("daily_status")

@api.post("/daily-status")
async def create_ds(body: DailyStatus, user: dict = Depends(get_current_user)):
    if not body.operator:
        body.operator = user.get("name") or user.get("email")
    return await insert_col("daily_status", body)

@api.put("/daily-status/{item_id}")
async def update_ds(item_id: str, body: DailyStatus, user: dict = Depends(get_current_user)):
    return await update_col("daily_status", item_id, body.model_dump(exclude={"id"}))

@api.delete("/daily-status/{item_id}")
async def delete_ds(item_id: str, user: dict = Depends(get_current_user)):
    return await delete_col("daily_status", item_id)

# ---------- COMPANY ----------
@api.get("/company")
async def get_company(user: dict = Depends(get_current_user)):
    doc = await db.company.find_one({"id": "company"})
    if not doc:
        default = Company().model_dump()
        await db.company.insert_one(default.copy())
        return default
    return clean_doc(doc)

@api.put("/company")
async def update_company(body: Company, admin: dict = Depends(require_admin)):
    data = body.model_dump()
    data["id"] = "company"
    await db.company.update_one({"id": "company"}, {"$set": data}, upsert=True)
    return data

# ---------- DASHBOARD ----------
def _range_dates(rng: str, date_from: Optional[str], date_to: Optional[str]):
    today = datetime.now(timezone.utc).date()
    if rng == "Today":
        return today.isoformat(), today.isoformat()
    if rng == "Yesterday":
        y = (today - timedelta(days=1)).isoformat()
        return y, y
    if rng == "Last 7 Days":
        return (today - timedelta(days=6)).isoformat(), today.isoformat()
    if rng == "Last 30 Days":
        return (today - timedelta(days=29)).isoformat(), today.isoformat()
    if rng == "Last 90 Days":
        return (today - timedelta(days=89)).isoformat(), today.isoformat()
    if rng == "This Month":
        return today.replace(day=1).isoformat(), today.isoformat()
    return date_from or (today - timedelta(days=29)).isoformat(), date_to or today.isoformat()

@api.get("/dashboard/summary")
async def dashboard_summary(
    rng: str = "Today",
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user_id: Optional[str] = None,
    branch_id: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    df, dt = _range_dates(rng, date_from, date_to)
    query: Dict[str, Any] = {"doc_date": {"$gte": df, "$lte": dt}}
    if user_id and user_id != "all":
        u = await db.users.find_one({"id": user_id})
        if u:
            query["operator"] = u.get("name") or u.get("email")
    if branch_id and branch_id != "all":
        query["branch_id"] = branch_id
    query = branch_scope_query(user, query)
    docs = await db.receipts.find(query).sort("doc_date", -1).to_list(length=None)
    docs = [clean_doc(d) for d in docs]

    services = [d for d in docs if (d.get("type") or "Service") == "Service"]
    receipts = [d for d in docs if d.get("type") == "Receipt"]

    service_amount = sum(float(d.get("amount") or 0) for d in services)
    advance_amount = sum(float(d.get("advance") or 0) for d in services)
    receipt_amount = sum(float(d.get("paid_amount") or 0) for d in receipts)
    total_receipt = advance_amount + receipt_amount

    return {
        "range": {"from": df, "to": dt, "label": rng},
        "kpis": {
            "service_count": len(services),
            "service_amount": service_amount,
            "advance_amount": advance_amount,
            "receipt_amount": receipt_amount,
            "total_receipt": total_receipt,
        },
        "services": services,
        "receipts": receipts,
    }

def personal_scope_query(user: dict, query: Dict[str, Any]) -> Dict[str, Any]:
    """For non-admin, non-branch users: restrict to entries assigned to them
    as Operator OR Supervisor. Admin & branch users see the full (branch-scoped) view."""
    if user.get("role") in ("admin", "branch"):
        return query
    name = user.get("name") or user.get("email")
    if not name:
        return query
    personal = {"$or": [{"operator": name}, {"supervisor": name}]}
    # Merge with existing $and / $or safely
    if "$or" in query:
        query = {"$and": [{"$or": query.pop("$or")}, personal, query]}
    else:
        existing = {k: v for k, v in query.items() if k != "$and"}
        rest = query.get("$and", [])
        query = {"$and": rest + [personal, existing]}
    return query

def user_has_perm(user: dict, module: str, action: str = "view") -> bool:
    """Only admin auto-bypasses. Every other role (including branch) must have
    the permission explicitly granted via Role Permissions."""
    if user.get("role") == "admin":
        return True
    p = (user.get("permissions") or {}).get(module) or {}
    return bool(p.get(action))

@api.get("/dashboard/overview")
async def dashboard_overview(branch_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    receipt_filter: Dict[str, Any] = {}
    if branch_id and branch_id != "all":
        receipt_filter["branch_id"] = branch_id
    receipt_filter = branch_scope_query(user, receipt_filter)
    receipt_filter = personal_scope_query(user, receipt_filter)

    # If user has no Receipt view permission, zero out stats
    if not user_has_perm(user, "Receipt", "view") and not user_has_perm(user, "Daily Assigned Service", "view"):
        return {
            "totals": {"service": 0, "receipt": 0, "customer": 0, "agent": 0, "daily_service": 0, "daily_receipt": 0},
            "series": [{"date": (datetime.now(timezone.utc).date() - timedelta(days=i)).isoformat(), "advance": 0, "receipt": 0} for i in range(29, -1, -1)],
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "scope": "restricted",
        }

    total_services = await db.receipts.count_documents({**receipt_filter})
    total_receipts_type = await db.receipts.count_documents({**receipt_filter, "type": "Receipt"})
    total_customers = await db.customers.count_documents({})
    total_agents = await db.agents.count_documents({})
    today = datetime.now(timezone.utc).date().isoformat()
    daily_services = await db.receipts.count_documents({**receipt_filter, "doc_date": today, "type": "Service"})
    daily_receipts = await db.receipts.count_documents({**receipt_filter, "doc_date": today, "type": "Receipt"})

    series = []
    for i in range(29, -1, -1):
        day = (datetime.now(timezone.utc).date() - timedelta(days=i)).isoformat()
        day_docs = await db.receipts.find({**receipt_filter, "doc_date": day}).to_list(1000)
        advance = sum(float(d.get("advance") or 0) for d in day_docs)
        receipt = sum(float(d.get("paid_amount") or 0) for d in day_docs if d.get("type") == "Receipt")
        series.append({"date": day, "advance": advance, "receipt": receipt})

    return {
        "totals": {
            "service": total_services,
            "receipt": total_receipts_type,
            "customer": total_customers,
            "agent": total_agents,
            "daily_service": daily_services,
            "daily_receipt": daily_receipts,
        },
        "series": series,
        "last_updated": datetime.now(timezone.utc).isoformat(),
        "scope": "personal" if user.get("role") not in ("admin", "branch") else "full",
    }

# ---------- AGING BUCKETS (Collection Health) ----------
@api.get("/dashboard/aging-buckets")
async def aging_buckets(user: dict = Depends(get_current_user)):
    """Aggregate pending balances into aging buckets: 0-15, 15-30, 30-60, 60+ days."""
    if not (
        user_has_perm(user, "Collection Health", "view")
        or user_has_perm(user, "Receipt", "view")
        or user.get("role") in ("admin", "branch", "manager")
    ):
        raise HTTPException(status_code=403, detail="Not permitted")

    today = datetime.now(timezone.utc).date()
    query: Dict[str, Any] = {"balance": {"$gt": 0}, "type": {"$ne": "Receipt"}}
    query = branch_scope_query(user, query)
    docs = await db.receipts.find(query).to_list(length=None)

    buckets = {
        "0-15":  {"label": "0-15 Days",  "count": 0, "amount": 0.0, "min": 0,  "max": 14},
        "15-30": {"label": "15-30 Days", "count": 0, "amount": 0.0, "min": 15, "max": 29},
        "30-60": {"label": "30-60 Days", "count": 0, "amount": 0.0, "min": 30, "max": 59},
        "60+":   {"label": "60+ Days",   "count": 0, "amount": 0.0, "min": 60, "max": 99999},
    }
    total_count = 0
    total_amount = 0.0
    for d in docs:
        try:
            age = (today - datetime.fromisoformat(d.get("doc_date", "")).date()).days
        except Exception:
            continue
        bal = float(d.get("balance") or 0)
        total_count += 1
        total_amount += bal
        for key, cfg in buckets.items():
            if cfg["min"] <= age <= cfg["max"]:
                cfg["count"] += 1
                cfg["amount"] += bal
                break
    return {
        "buckets": [
            {"key": k, "label": v["label"], "count": v["count"], "amount": v["amount"], "min_days": v["min"]}
            for k, v in buckets.items()
        ],
        "total": {"count": total_count, "amount": total_amount},
    }

# ---------- PENDING REMINDERS (15+ days overdue) ----------
def _can_view_reminders(user: dict) -> bool:
    role = user.get("role")
    if role in ("admin", "branch", "manager"):
        return True
    # Also permit anyone with explicit Receipt view perm
    return user_has_perm(user, "Receipt", "view")

# ---------- DOCUMENT PENDING (Remark-flagged holds) ----------
@api.get("/dashboard/document-pending")
async def document_pending(user: dict = Depends(get_current_user)):
    """Receipts flagged with a pending-reason remark (remark_1) and still not started/completed.
    Branch-scoped: each branch sees only its own document-pending items."""
    query: Dict[str, Any] = {
        "remark_1": {"$nin": [None, ""]},
        "status": {"$in": ["Pending", "In Progress"]},
        "type": {"$ne": "Receipt"},
        "document_pending_cleared": {"$ne": True},
    }
    query = branch_scope_query(user, query)
    docs = await db.receipts.find(query).sort("doc_date", -1).to_list(500)
    items = []
    for d in docs:
        d = clean_doc(d)
        items.append({
            "id": d.get("id"),
            "doc_no": d.get("doc_no"),
            "doc_date": d.get("doc_date"),
            "application_id": d.get("application_id") or "",
            "customer_name": d.get("customer_name"),
            "mobile": d.get("mobile"),
            "service_name": d.get("service_name"),
            "remark": d.get("remark_1") or "",
            "status": d.get("status") or "Pending",
            "operator": d.get("operator") or "",
            "supervisor": d.get("supervisor") or "",
            "branch_name": d.get("branch_name") or "",
            "amount": float(d.get("amount") or 0),
            "balance": float(d.get("balance") or 0),
        })
    return {"count": len(items), "items": items}

@api.patch("/receipts/{item_id}/document-pending/clear")
async def clear_document_pending(item_id: str, body: Dict[str, Any] = None, user: dict = Depends(get_current_user)):
    """Staff/branch/admin acknowledges the pending document has been resolved —
    the item is removed from the Document Pending dashboard widget.
    Setting `cleared=false` un-clears (item reappears)."""
    if user.get("role") not in ("admin", "branch", "manager") and not user_has_perm(user, "Receipt", "edit"):
        raise HTTPException(status_code=403, detail="Not permitted")
    cleared = True if not body else bool(body.get("cleared", True))
    r = await db.receipts.update_one({"id": item_id}, {"$set": {"document_pending_cleared": cleared}})
    if r.matched_count == 0:
        raise HTTPException(404, "Receipt not found")
    return {"ok": True, "cleared": cleared}

@api.get("/dashboard/pending-reminders")
async def pending_reminders(
    min_days: int = 15,
    user: dict = Depends(get_current_user),
):
    """Return receipts with outstanding balance older than min_days,
    excluding items whose snooze window is still active."""
    if not _can_view_reminders(user):
        raise HTTPException(status_code=403, detail="Not permitted")

    today = datetime.now(timezone.utc).date()
    cutoff = (today - timedelta(days=min_days)).isoformat()
    today_iso = today.isoformat()

    query: Dict[str, Any] = {
        "balance": {"$gt": 0},
        "doc_date": {"$lte": cutoff},
        "type": {"$ne": "Receipt"},  # only original service rows
        "reminder_cleared": {"$ne": True},
    }
    query = branch_scope_query(user, query)
    docs = await db.receipts.find(query).sort("doc_date", 1).to_list(500)

    items = []
    for d in docs:
        d = clean_doc(d)
        # Skip snoozed
        snooze = d.get("reminder_snoozed_until") or ""
        if snooze and snooze >= today_iso:
            continue
        # Skip if contacted within snooze window (7 days by default)
        contacted = d.get("reminder_contacted_at") or ""
        if contacted:
            try:
                c_date = contacted[:10]
                delta = (today - datetime.fromisoformat(c_date).date()).days
                if delta < 7:
                    continue
            except Exception:
                pass
        # Compute days overdue
        try:
            days_overdue = (today - datetime.fromisoformat(d.get("doc_date")).date()).days
        except Exception:
            days_overdue = 0
        items.append({
            "id": d.get("id"),
            "doc_no": d.get("doc_no"),
            "doc_date": d.get("doc_date"),
            "application_id": d.get("application_id") or d.get("doc_no"),
            "customer_name": d.get("customer_name"),
            "mobile": d.get("mobile"),
            "service_name": d.get("service_name"),
            "balance": float(d.get("balance") or 0),
            "days_overdue": days_overdue,
            "branch_name": d.get("branch_name"),
            "operator": d.get("operator"),
            "supervisor": d.get("supervisor"),
        })

    # Sort by most overdue first
    items.sort(key=lambda x: x["days_overdue"], reverse=True)
    return {
        "count": len(items),
        "min_days": min_days,
        "items": items,
    }

@api.post("/dashboard/pending-reminders/{receipt_id}/action")
async def pending_reminder_action(
    receipt_id: str,
    body: Dict[str, Any],
    user: dict = Depends(get_current_user),
):
    if not _can_view_reminders(user):
        raise HTTPException(status_code=403, detail="Not permitted")
    action = (body or {}).get("action", "")
    doc = await db.receipts.find_one({"id": receipt_id})
    if not doc:
        raise HTTPException(404, "Receipt not found")
    # Branch isolation
    if user.get("role") == "branch" and doc.get("branch_id") != user.get("id"):
        raise HTTPException(403, "Not permitted")

    today = datetime.now(timezone.utc).date()
    if action == "contacted":
        update = {
            "reminder_contacted_at": now_iso(),
            "reminder_contacted_by": user.get("name") or user.get("email"),
        }
    elif action == "snooze":
        days = int((body or {}).get("days", 15))
        until = (today + timedelta(days=days)).isoformat()
        update = {
            "reminder_snoozed_until": until,
            "reminder_snoozed_by": user.get("name") or user.get("email"),
        }
    elif action == "clear":
        update = {
            "reminder_cleared": True,
            "reminder_cleared_at": now_iso(),
            "reminder_cleared_by": user.get("name") or user.get("email"),
        }
    elif action == "unclear":
        update = {"reminder_cleared": False}
    else:
        raise HTTPException(400, "Invalid action")

    await db.receipts.update_one({"id": receipt_id}, {"$set": update})
    return {"ok": True, "action": action}

# ---------- ATTENDANCE ----------
class AttendanceMark(BaseModel):
    user_id: str
    date: str            # YYYY-MM-DD
    status: str          # "present" | "absent"
    reason: Optional[str] = ""

def _attendance_admin(user: dict) -> bool:
    return (
        user.get("role") in ("admin", "branch")
        or user_has_perm(user, "Attendance", "edit")
    )

def _attendance_view(user: dict) -> bool:
    return (
        user.get("role") in ("admin", "branch", "manager")
        or user_has_perm(user, "Attendance", "view")
    )

@api.get("/attendance")
async def list_attendance(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user_id: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    """Return the list of attendance records + list of eligible users for the given range."""
    if not _attendance_view(user):
        raise HTTPException(403, "Not permitted")
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    df = date_from or today.replace(day=1).isoformat()
    dt = date_to or today.isoformat()
    q: Dict[str, Any] = {"date": {"$gte": df, "$lte": dt}}
    if user_id:
        q["user_id"] = user_id
    if user.get("role") == "branch":
        # branch owner sees only their own staff
        q["branch_id"] = user.get("id")
    records = await db.attendance.find(q).sort("date", 1).to_list(20000)
    records = [clean_doc(r) for r in records]
    # Eligible users for the matrix (active users only)
    uq: Dict[str, Any] = {"active": {"$ne": False}}
    if user.get("role") == "branch":
        uq["branch_id"] = user.get("id")
    users = await db.users.find(uq).sort("name", 1).to_list(500)
    users_out = [{
        "id": u.get("id"), "name": u.get("name"), "email": u.get("email"),
        "role": u.get("role"), "branch_id": u.get("branch_id"),
    } for u in users]
    return {"date_from": df, "date_to": dt, "records": records, "users": users_out}

@api.post("/attendance/mark")
async def mark_attendance(body: AttendanceMark, user: dict = Depends(get_current_user)):
    """Admin/branch (or user with Attendance.edit) marks a staff member's attendance for a date.
    Upserts — one record per (user_id, date). If status='absent' a reason is required."""
    if not _attendance_admin(user):
        raise HTTPException(403, "Not permitted")
    status = (body.status or "").lower().strip()
    if status not in ("present", "absent"):
        raise HTTPException(400, "status must be 'present' or 'absent'")
    reason = (body.reason or "").strip()
    if status == "absent" and not reason:
        raise HTTPException(400, "Please provide a reason for marking absent")
    target = await db.users.find_one({"id": body.user_id})
    if not target:
        raise HTTPException(404, "User not found")
    now = now_iso()
    update = {
        "user_id": body.user_id,
        "user_name": target.get("name") or target.get("email"),
        "user_email": target.get("email"),
        "user_role": target.get("role"),
        "branch_id": target.get("branch_id") or "",
        "date": body.date,
        "status": status,
        "source": "manual",
        "reason": reason,
        "marked_by": user.get("name") or user.get("email"),
        "marked_at": now,
    }
    existing = await db.attendance.find_one({"user_id": body.user_id, "date": body.date})
    if existing:
        await db.attendance.update_one({"id": existing["id"]}, {"$set": update})
        rec_id = existing["id"]
    else:
        update["id"] = new_id()
        update["created_at"] = now
        await db.attendance.insert_one(update)
        rec_id = update["id"]
    doc = await db.attendance.find_one({"id": rec_id})
    return clean_doc(doc)

@api.delete("/attendance/{rec_id}")
async def delete_attendance(rec_id: str, user: dict = Depends(get_current_user)):
    """Clear a manual attendance entry."""
    if not _attendance_admin(user):
        raise HTTPException(403, "Not permitted")
    r = await db.attendance.delete_one({"id": rec_id})
    if r.deleted_count == 0:
        raise HTTPException(404, "Not found")
    return {"ok": True}

@api.get("/export/attendance")
async def export_attendance_xlsx(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    if not _attendance_view(user):
        raise HTTPException(403, "Not permitted")
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    df = date_from or today.replace(day=1).isoformat()
    dt = date_to or today.isoformat()
    # Fetch all active staff + absent records; enumerate every (user × date) pair.
    uq: Dict[str, Any] = {"active": {"$ne": False}}
    if user.get("role") == "branch":
        uq["branch_id"] = user.get("id")
    all_users = await db.users.find(uq).sort("name", 1).to_list(500)
    q: Dict[str, Any] = {"date": {"$gte": df, "$lte": dt}, "status": "absent"}
    if user.get("role") == "branch":
        q["branch_id"] = user.get("id")
    absent_records = await db.attendance.find(q).to_list(length=None)
    absent_lookup = {(r["user_id"], r["date"]): r for r in absent_records}
    # Build day list (df..min(dt, today))
    from datetime import date as _d
    def to_date(s): return _d.fromisoformat(s)
    df_d = to_date(df); dt_d = min(to_date(dt), today)
    days = []
    cur = df_d
    while cur <= dt_d:
        days.append(cur.isoformat()); cur = cur.fromordinal(cur.toordinal() + 1)
    headers = ["Sr. No", "Date", "Staff Name", "Email", "Role", "Status", "Reason", "Marked By"]
    rows = []
    p_count = a_count = 0; sr = 0
    for u in all_users:
        for d in days:
            rec = absent_lookup.get((u.get("id"), d))
            sr += 1
            if rec:
                a_count += 1
                rows.append([sr, d, u.get("name") or u.get("email"), u.get("email"), u.get("role"), "ABSENT", rec.get("reason") or "", rec.get("marked_by") or ""])
            else:
                p_count += 1
                rows.append([sr, d, u.get("name") or u.get("email"), u.get("email"), u.get("role"), "PRESENT", "", "(default)"])
    rows.append(["", "", "", "", "", "", "", ""])
    rows.append(["TOTAL", f"{df} to {dt}", f"Present: {p_count}", "", "", f"Absent: {a_count}", "", f"Rows: {len(rows)-1}"])
    xlsx = _write_xlsx("attendance", headers, rows)
    return Response(content=xlsx, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="attendance.xlsx"'})

@api.get("/export-pdf/attendance")
async def export_attendance_pdf(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    absent_only: Optional[bool] = False,
    user: dict = Depends(get_current_user),
):
    if not _attendance_view(user):
        raise HTTPException(403, "Not permitted")
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    df = date_from or today.replace(day=1).isoformat()
    dt = date_to or today.isoformat()
    uq: Dict[str, Any] = {"active": {"$ne": False}}
    if user.get("role") == "branch":
        uq["branch_id"] = user.get("id")
    all_users = await db.users.find(uq).sort("name", 1).to_list(500)
    q: Dict[str, Any] = {"date": {"$gte": df, "$lte": dt}, "status": "absent"}
    if user.get("role") == "branch":
        q["branch_id"] = user.get("id")
    absent_records = await db.attendance.find(q).to_list(length=None)
    absent_lookup = {(r["user_id"], r["date"]): r for r in absent_records}
    from datetime import date as _d
    def to_date(s): return _d.fromisoformat(s)
    df_d = to_date(df); dt_d = min(to_date(dt), today)
    days = []
    cur = df_d
    while cur <= dt_d:
        days.append(cur.isoformat()); cur = cur.fromordinal(cur.toordinal() + 1)
    headers = ["Sr", "Date", "Staff", "Role", "Status", "Reason", "Marked By"]
    rows = []
    p_count = a_count = 0; sr = 0
    for u in all_users:
        for d in days:
            rec = absent_lookup.get((u.get("id"), d))
            if rec:
                sr += 1; a_count += 1
                rows.append([sr, d, u.get("name") or u.get("email"), u.get("role"), "ABSENT", (rec.get("reason") or "")[:80], rec.get("marked_by") or ""])
            elif not absent_only:
                sr += 1; p_count += 1
                rows.append([sr, d, u.get("name") or u.get("email"), u.get("role"), "PRESENT", "—", "(default)"])
    total_row = [""] * len(headers)
    total_row[0] = "TOTAL"
    total_row[4] = f"P: {p_count}  A: {a_count}"
    total_row[6] = f"Rows: {len(rows)}"
    rows.append(total_row)
    subtitle = f"Range: {df} to {dt}  •  Present: {p_count}  •  Absent: {a_count}  •  Rows: {len(rows)-1}"
    pdf = _write_pdf("SHREE SAMARTH CONSULTANCY — Staff Attendance Report", subtitle, headers, rows)
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="attendance.pdf"'})

# ---------- END ATTENDANCE ----------

# ---------- NOTICE ----------
@api.get("/settings/notice")
async def get_notice(user: dict = Depends(get_current_user)):
    """Return the current admin notice (any authenticated user can read)."""
    doc = await db.settings.find_one({"id": "notice"})
    if not doc:
        return {"id": "notice", "active": False, "message": "", "updated_at": "", "updated_by": ""}
    return clean_doc(doc)

class NoticeBody(BaseModel):
    active: bool = False
    message: str = ""

@api.put("/settings/notice")
async def set_notice(body: NoticeBody, user: dict = Depends(get_current_user)):
    """Update the admin notice. Admin/branch or Notice.edit permission required."""
    if user.get("role") not in ("admin", "branch") and not user_has_perm(user, "Notice", "edit"):
        raise HTTPException(403, "Not permitted to edit notice")
    update = {
        "id": "notice",
        "active": bool(body.active),
        "message": (body.message or "").strip(),
        "updated_at": now_iso(),
        "updated_by": user.get("name") or user.get("email"),
    }
    await db.settings.update_one({"id": "notice"}, {"$set": update}, upsert=True)
    return update

@api.get("/search/services")
async def search_services(q: str = "", user: dict = Depends(get_current_user)):
    if not q:
        return []
    query: Dict[str, Any] = {"$or": [
        {"doc_no": {"$regex": q, "$options": "i"}},
        {"mobile": {"$regex": q, "$options": "i"}},
        {"customer_name": {"$regex": q, "$options": "i"}},
        {"agent_name": {"$regex": q, "$options": "i"}},
        {"service_name": {"$regex": q, "$options": "i"}},
    ]}
    query = branch_scope_query(user, query)
    query = personal_scope_query(user, query)
    docs = await db.receipts.find(query).sort("doc_date", -1).limit(100).to_list(100)
    return [clean_doc(d) for d in docs]

@api.get("/dashboard/stats")
async def dashboard_stats(user: dict = Depends(get_current_user)):
    total_customers = await db.customers.count_documents({})
    total_agents = await db.agents.count_documents({})
    total_services = await db.services.count_documents({})
    total_receipts = await db.receipts.count_documents({})
    today = datetime.now(timezone.utc).date().isoformat()
    today_receipts = await db.receipts.find({"doc_date": today}).to_list(500)
    today_revenue = sum(float(r.get("paid_amount", 0) or 0) for r in today_receipts)

    pipeline = [{"$group": {"_id": None, "total": {"$sum": "$paid_amount"}}}]
    agg = await db.receipts.aggregate(pipeline).to_list(1)
    total_revenue = float(agg[0]["total"]) if agg else 0.0

    # Last 7 days revenue series
    series = []
    for i in range(6, -1, -1):
        day = (datetime.now(timezone.utc).date() - timedelta(days=i)).isoformat()
        day_docs = await db.receipts.find({"doc_date": day}).to_list(500)
        day_rev = sum(float(r.get("paid_amount", 0) or 0) for r in day_docs)
        series.append({"date": day, "revenue": day_rev, "count": len(day_docs)})

    # Recent receipts
    recent = await db.receipts.find({}).sort("created_at", -1).to_list(8)
    return {
        "total_customers": total_customers,
        "total_agents": total_agents,
        "total_services": total_services,
        "total_receipts": total_receipts,
        "today_revenue": today_revenue,
        "total_revenue": total_revenue,
        "series": series,
        "recent_receipts": [clean_doc(r) for r in recent],
    }

# ---------- MIS REPORT + EXCEL ----------
@api.get("/mis-report")
async def mis_report(
    type: Optional[str] = None,
    subtype: Optional[str] = None,
    rng: str = "Last 90 Days",
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    branch_id: Optional[str] = None,
    balance_only: Optional[bool] = False,
    user: dict = Depends(get_current_user),
):
    df, dt = _range_dates(rng, date_from, date_to)
    query: Dict[str, Any] = {"doc_date": {"$gte": df, "$lte": dt}}
    if type and type not in ("", "All"):
        query["type"] = type
    if branch_id and branch_id != "all":
        query["branch_id"] = branch_id
    if balance_only:
        query["balance"] = {"$gt": 0}
    query = branch_scope_query(user, query)
    docs = await db.receipts.find(query).sort("doc_date", -1).to_list(length=None)
    return [clean_doc(d) for d in docs]

def _write_xlsx(sheet_name: str, headers: List[str], rows: List[List[Any]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name[:31]
    ws.append(headers)
    for r in rows:
        ws.append(r)
    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)
    return stream.getvalue()

@api.get("/export/{resource}")
async def export_resource(
    resource: str,
    rng: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    type: Optional[str] = None,
    branch_id: Optional[str] = None,
    balance_only: Optional[bool] = False,
    user: dict = Depends(get_current_user),
):
    resource_map = {
        "customers": ("customers", ["account", "mobile", "gst", "pan", "fssai", "cin", "email", "owner", "display_name"]),
        "agents": ("agents", ["name", "mobile", "email", "commission_pct", "active"]),
        "services": ("services", ["name", "code", "rate", "sac_code", "active"]),
        "payment-types": ("payment_types", ["payment_type", "code", "abbreviation", "sort_order"]),
        "receipts": ("receipts", ["doc_no", "doc_date", "type", "service_name", "customer_name", "mobile", "agent_name", "payment_type", "amount", "fee", "advance", "paid_amount", "balance", "status", "operator"]),
        "daily-status": ("daily_status", ["date", "operator", "total_receipts", "cash_amount", "online_amount", "total_amount", "remark"]),
        "mis-report": ("receipts", ["doc_no", "doc_date", "type", "service_name", "customer_name", "mobile", "agent_name", "payment_type", "amount", "fee", "advance", "paid_amount", "balance", "status", "operator"]),
    }
    if resource not in resource_map:
        raise HTTPException(400, "Unknown resource")
    # Restrict customer export to admin only
    if resource == "customers" and user.get("role") != "admin":
        raise HTTPException(403, "Admin only")
    # Restrict receipts export to admin only
    if resource == "receipts" and user.get("role") != "admin":
        raise HTTPException(403, "Admin only")
    col, fields = resource_map[resource]

    # Balance-only export: simplified columns
    if resource == "mis-report" and balance_only:
        fields = ["customer_name", "mobile", "doc_no", "service_name", "amount", "advance", "paid_amount", "balance"]

    # Apply date/type/branch filters for mis-report & receipts
    query: Dict[str, Any] = {}
    if resource in ("mis-report", "receipts") and (rng or date_from or date_to or type or branch_id or balance_only):
        df, dt = _range_dates(rng or "Custom", date_from, date_to)
        query["doc_date"] = {"$gte": df, "$lte": dt}
        if type and type not in ("", "All"):
            query["type"] = type
        if branch_id and branch_id != "all":
            query["branch_id"] = branch_id
        if balance_only:
            query["balance"] = {"$gt": 0}
        query = branch_scope_query(user, query)

    docs = await db[col].find(query).sort("created_at", -1).to_list(length=None)
    rows = [[d.get(f, "") for f in fields] for d in docs]

    # Add totals row for mis-report / receipts
    if resource in ("mis-report", "receipts") and rows:
        idx = {f: i for i, f in enumerate(fields)}
        totals = {"amount": 0.0, "advance": 0.0, "paid_amount": 0.0, "balance": 0.0}
        for r in rows:
            for k in totals:
                try: totals[k] += float(r[idx[k]] or 0)
                except Exception: pass
        totals_row = ["" for _ in fields]
        totals_row[idx.get("doc_no", 0)] = "TOTALS"
        for k, v in totals.items():
            if k in idx:
                totals_row[idx[k]] = round(v, 2)
        rows.append(totals_row)

    xlsx = _write_xlsx(resource, fields, rows)
    filename = f"{resource}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.xlsx"
    return StreamingResponse(
        io.BytesIO(xlsx),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

# ---------- PDF Export ----------
def _write_pdf(title: str, subtitle: str, headers: List[str], rows: List[List[Any]], totals: Optional[Dict[str, Any]] = None) -> bytes:
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=18, textColor=colors.black)
    sub = ParagraphStyle("sub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#333333"))
    story = [Paragraph(title, h1), Paragraph(subtitle, sub), Spacer(1, 8)]

    data = [headers] + [[str(c) if c is not None else "" for c in r] for r in rows]

    # Optional totals row
    if totals:
        totals_row = [""] * len(headers)
        totals_row[0] = "TOTALS"
        for key, col_idx in totals.get("cols", {}).items():
            v = totals["values"].get(key, 0)
            try:
                totals_row[col_idx] = f"Rs. {float(v):,.2f}"
            except Exception:
                totals_row[col_idx] = str(v)
        data.append(totals_row)

    table = Table(data, repeatRows=1)
    style_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.black),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
        ("TOPPADDING", (0, 0), (-1, 0), 6),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#999999")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F2F2")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TEXTCOLOR", (0, 1), (-1, -1), colors.black),
    ]
    if totals:
        # style the last row (totals) in solid black on white — bold underline effect
        last = len(data) - 1
        style_cmds += [
            ("BACKGROUND", (0, last), (-1, last), colors.HexColor("#DDDDDD")),
            ("TEXTCOLOR", (0, last), (-1, last), colors.black),
            ("FONTNAME", (0, last), (-1, last), "Helvetica-Bold"),
            ("FONTSIZE", (0, last), (-1, last), 9),
            ("TOPPADDING", (0, last), (-1, last), 6),
            ("BOTTOMPADDING", (0, last), (-1, last), 6),
            ("LINEABOVE", (0, last), (-1, last), 1.2, colors.black),
        ]
    table.setStyle(TableStyle(style_cmds))
    story.append(table)

    # Summary bar under the table
    if totals:
        story.append(Spacer(1, 10))
        summary_style = ParagraphStyle("sm", parent=styles["Normal"], fontSize=10, textColor=colors.black, fontName="Helvetica-Bold")
        bits = []
        for k, v in totals["values"].items():
            try:
                bits.append(f"<b>{k.replace('_',' ').title()}:</b> Rs. {float(v):,.2f}")
            except Exception:
                bits.append(f"<b>{k}:</b> {v}")
        bits.append(f"<b>Records:</b> {totals.get('records', '-')}")
        story.append(Paragraph("   |   ".join(bits), summary_style))

    doc.build(story)
    buf.seek(0)
    return buf.getvalue()

@api.get("/export-pdf/{resource}")
async def export_pdf(
    resource: str,
    rng: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    type: Optional[str] = None,
    branch_id: Optional[str] = None,
    balance_only: Optional[bool] = False,
    user: dict = Depends(get_current_user),
):
    if resource in ("mis-report", "receipts"):
        col = "receipts"
        if balance_only:
            fields = ["customer_name", "mobile", "doc_no", "service_name", "amount", "advance", "paid_amount", "balance"]
            headers = ["Customer", "Mobile", "Doc No", "Service", "Total", "Advance", "Paid", "Balance"]
        else:
            fields = ["doc_no", "doc_date", "type", "service_name", "customer_name", "mobile", "payment_type", "amount", "advance", "paid_amount", "balance", "supervisor"]
            headers = ["Doc No", "Date", "Type", "Service", "Customer", "Mobile", "Payment", "Amount", "Advance", "Paid", "Balance", "Login By"]

        # Resolve effective date range using shared helper (Today / Yesterday / Custom / etc.)
        df, dt = _range_dates(rng or "Custom", date_from, date_to)
        query: Dict[str, Any] = {"doc_date": {"$gte": df, "$lte": dt}}
        if type and type not in ("", "All"):
            query["type"] = type
        if branch_id and branch_id != "all":
            query["branch_id"] = branch_id
        if balance_only:
            query["balance"] = {"$gt": 0}
        query = branch_scope_query(user, query)

        docs = await db[col].find(query).sort("doc_date", -1).to_list(length=None)
    else:
        raise HTTPException(400, "PDF not supported for this resource")

    # Build rows with special semantics:
    # - Paid column: 0 for Service rows (advance is separate); actual paid_amount for Receipt rows
    rows = []
    for d in docs:
        row = []
        is_service = (d.get("type") or "Service") == "Service"
        for f in fields:
            if f == "paid_amount":
                row.append(0 if is_service else d.get("paid_amount", 0))
            else:
                row.append(d.get(f, ""))
        rows.append(row)

    # Compute totals (using the same paid-display rule)
    total_amount = sum(float(d.get("amount") or 0) for d in docs)
    total_advance = sum(float(d.get("advance") or 0) for d in docs)
    total_paid = sum(float(d.get("paid_amount") or 0) for d in docs if (d.get("type") or "Service") != "Service")
    total_balance = sum(float(d.get("balance") or 0) for d in docs)
    totals = {
        "cols": {
            "amount":       fields.index("amount"),
            "advance":      fields.index("advance"),
            "paid_amount":  fields.index("paid_amount"),
            "balance":      fields.index("balance"),
        },
        "values": {
            "amount":       total_amount,
            "advance":      total_advance,
            "paid_amount":  total_paid,
            "balance":      total_balance,
        },
        "records": len(rows),
    }
    subtitle = (
        f"Range: {df} to {dt}  •  Type: {type or 'All'}  •  Branch: {branch_id or 'All'}  •  "
        f"{'View: Balance Only  •  ' if balance_only else ''}"
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}  •  Records: {len(rows)}"
    )
    title = "SHREE SAMARTH CONSULTANCY — MIS Report (Pending Balance)" if balance_only else "SHREE SAMARTH CONSULTANCY — MIS Report"
    pdf = _write_pdf(title, subtitle, headers, rows, totals=totals)
    filename = f"{resource}{'-balance' if balance_only else ''}-{df}_to_{dt}-{datetime.now().strftime('%H%M%S')}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

# ---------- REPORTS ----------
STATUSES = ["Pending", "In Progress", "Completed", "Delivered"]

def _bucket_status(docs):
    b = {s: {"count": 0, "amount": 0.0, "paid": 0.0, "balance": 0.0} for s in STATUSES}
    for d in docs:
        s = d.get("status") or "Pending"
        if s not in b:
            b[s] = {"count": 0, "amount": 0.0, "paid": 0.0, "balance": 0.0}
        b[s]["count"] += 1
        b[s]["amount"] += float(d.get("amount") or 0)
        b[s]["paid"] += float(d.get("paid_amount") or 0)
        b[s]["balance"] += float(d.get("balance") or 0)
    return b

@api.get("/reports/branch-wise")
async def report_branch_wise(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    rng: str = "Last 30 Days",
    user: dict = Depends(get_current_user),
):
    df, dt = _range_dates(rng, date_from, date_to)
    query: Dict[str, Any] = {"doc_date": {"$gte": df, "$lte": dt}}
    query = branch_scope_query(user, query)
    docs = await db.receipts.find(query).to_list(length=None)

    # Group by branch_id (fallback to "Unassigned")
    branches = await db.branches.find({}).to_list(500)
    branch_lookup = {b["id"]: b["name"] for b in branches}

    grouped: Dict[str, List[dict]] = {}
    for d in docs:
        key = d.get("branch_id") or "unassigned"
        grouped.setdefault(key, []).append(d)

    rows = []
    for bid, ds in grouped.items():
        name = branch_lookup.get(bid, "Unassigned") if bid != "unassigned" else "Unassigned"
        buckets = _bucket_status(ds)
        rows.append({
            "branch_id": bid,
            "branch_name": name,
            "total_count": len(ds),
            "total_amount": sum(float(d.get("amount") or 0) for d in ds),
            "total_paid": sum(float(d.get("paid_amount") or 0) for d in ds),
            "total_balance": sum(float(d.get("balance") or 0) for d in ds),
            "by_status": buckets,
            "completed_not_delivered": buckets.get("Completed", {}).get("count", 0),
            "completed_not_delivered_amount": buckets.get("Completed", {}).get("amount", 0),
        })
    rows.sort(key=lambda r: r["total_amount"], reverse=True)
    return {"range": {"from": df, "to": dt, "label": rng}, "rows": rows}

@api.get("/reports/operator-wise")
async def report_operator_wise(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    rng: str = "Last 30 Days",
    only_mine: bool = False,
    user: dict = Depends(get_current_user),
):
    df, dt = _range_dates(rng, date_from, date_to)
    query: Dict[str, Any] = {"doc_date": {"$gte": df, "$lte": dt}}
    if only_mine:
        query["operator"] = user.get("name") or user.get("email")
    query = branch_scope_query(user, query)
    docs = await db.receipts.find(query).to_list(length=None)

    grouped: Dict[str, List[dict]] = {}
    for d in docs:
        key = d.get("operator") or "Unassigned"
        grouped.setdefault(key, []).append(d)

    rows = []
    for op, ds in grouped.items():
        buckets = _bucket_status(ds)
        rows.append({
            "operator": op,
            "total_count": len(ds),
            "total_amount": sum(float(d.get("amount") or 0) for d in ds),
            "by_status": buckets,
            "pending_count": buckets.get("Pending", {}).get("count", 0),
            "in_progress_count": buckets.get("In Progress", {}).get("count", 0),
            "completed_count": buckets.get("Completed", {}).get("count", 0),
            "delivered_count": buckets.get("Delivered", {}).get("count", 0),
        })
    rows.sort(key=lambda r: r["pending_count"] + r["in_progress_count"], reverse=True)
    return {"range": {"from": df, "to": dt, "label": rng}, "rows": rows}

# ---------- MARK DELIVERED / STATUS ----------
@api.patch("/receipts/{item_id}/urgent")
async def patch_receipt_urgent(item_id: str, body: Dict[str, Any], user: dict = Depends(get_current_user)):
    """Toggle the urgent flag on a receipt. Requires Urgent Work.edit permission
    (admin/branch/manager bypass). When marking urgent, `urgent_reason` is required
    so the operator knows why the customer prioritised this."""
    if not (
        user.get("role") in ("admin", "branch", "manager")
        or user_has_perm(user, "Urgent Work", "edit")
    ):
        raise HTTPException(status_code=403, detail="Not permitted to flag urgent work")
    val = bool(body.get("is_urgent", True))
    update: Dict[str, Any] = {"is_urgent": val}
    if val:
        reason = (body.get("urgent_reason") or "").strip()
        if not reason:
            raise HTTPException(status_code=400, detail="Please provide a reason for marking this as urgent")
        update["urgent_reason"] = reason
    else:
        update["urgent_reason"] = ""
    r = await db.receipts.update_one({"id": item_id}, {"$set": update})
    if r.matched_count == 0:
        raise HTTPException(404, "Receipt not found")
    doc = await db.receipts.find_one({"id": item_id})
    return clean_doc(doc)

@api.get("/dashboard/urgent")
async def dashboard_urgent(user: dict = Depends(get_current_user)):
    """List urgent receipts that are not yet Delivered — branch-scoped."""
    if not (
        user.get("role") in ("admin", "branch", "manager")
        or user_has_perm(user, "Urgent Work", "view")
        or user_has_perm(user, "Receipt", "view")
    ):
        raise HTTPException(status_code=403, detail="Not permitted")
    query: Dict[str, Any] = {"is_urgent": True, "status": {"$ne": "Delivered"}}
    query = branch_scope_query(user, query)
    docs = await db.receipts.find(query).sort("doc_date", -1).to_list(500)
    items = []
    for d in docs:
        items.append({
            "id": d.get("id"), "doc_no": d.get("doc_no"), "doc_date": d.get("doc_date"),
            "customer_name": d.get("customer_name"), "mobile": d.get("mobile"),
            "service_name": d.get("service_name"), "operator": d.get("operator"),
            "status": d.get("status") or "Pending",
            "balance": float(d.get("balance") or 0),
            "amount": float(d.get("amount") or 0),
            "urgent_reason": d.get("urgent_reason") or "",
        })
    return {"count": len(items), "items": items}


@api.get("/dashboard/ready-for-broadcast")
async def dashboard_ready_for_broadcast(user: dict = Depends(get_current_user)):
    """List of receipts whose work is COMPLETED (ready for the customer to
    collect) but which have not yet been marked Delivered. Used by the bulk
    'WhatsApp Ready' broadcast dialog on the dashboard. Branch-scoped."""
    if not (
        user.get("role") in ("admin", "branch", "manager")
        or user_has_perm(user, "Receipt", "view")
        or user_has_perm(user, "Daily Assigned Service", "view")
    ):
        raise HTTPException(status_code=403, detail="Not permitted")
    query: Dict[str, Any] = {"status": "Completed", "type": {"$ne": "Receipt"}}
    query = branch_scope_query(user, query)
    docs = await db.receipts.find(query).sort("completed_date", -1).to_list(length=None)
    items: List[Dict[str, Any]] = []
    for d in docs:
        mobile = str(d.get("mobile") or "").strip()
        if not mobile:
            # Skip records without a phone number — nothing to send to
            continue
        items.append({
            "id": d.get("id"),
            "doc_no": d.get("doc_no"),
            "doc_date": d.get("doc_date"),
            "completed_date": d.get("completed_date") or "",
            "customer_name": d.get("customer_name") or "",
            "mobile": mobile,
            "service_name": d.get("service_name") or "",
            "operator": d.get("operator") or "",
            "branch_name": d.get("branch_name") or "",
            "application_id": d.get("application_id") or "",
        })
    return {"count": len(items), "items": items}


def _check_urgent_view_perm(user: dict):
    if not (
        user.get("role") in ("admin", "branch", "manager")
        or user_has_perm(user, "Urgent Work", "view")
        or user_has_perm(user, "Receipt", "view")
    ):
        raise HTTPException(status_code=403, detail="Not permitted")


async def _fetch_urgent_docs(user: dict):
    query: Dict[str, Any] = {"is_urgent": True, "status": {"$ne": "Delivered"}}
    query = branch_scope_query(user, query)
    return await db.receipts.find(query).sort("doc_date", -1).to_list(1000)


@api.get("/urgent-work/export")
async def export_urgent_work_xlsx(user: dict = Depends(get_current_user)):
    _check_urgent_view_perm(user)
    docs = await _fetch_urgent_docs(user)
    headers = ["Sr.", "Doc No", "Date", "Customer", "Mobile", "Service", "Operator", "Status", "Amount", "Balance", "Urgent Reason"]
    rows: List[List[Any]] = []
    for i, d in enumerate(docs, 1):
        rows.append([
            i,
            d.get("doc_no") or "",
            d.get("doc_date") or "",
            d.get("customer_name") or "",
            d.get("mobile") or "",
            d.get("service_name") or "",
            d.get("operator") or "",
            d.get("status") or "Pending",
            float(d.get("amount") or 0),
            float(d.get("balance") or 0),
            d.get("urgent_reason") or "",
        ])
    total_balance = sum(r[9] for r in rows)
    total_amount = sum(r[8] for r in rows)
    if rows:
        rows.append(["TOTALS", "", "", "", "", "", "", "", round(total_amount, 2), round(total_balance, 2), f"{len(docs)} urgent"])
    xlsx = _write_xlsx("Urgent Work", headers, rows)
    filename = f"urgent-work-{datetime.now().strftime('%Y%m%d-%H%M%S')}.xlsx"
    return StreamingResponse(
        io.BytesIO(xlsx),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@api.get("/urgent-work/export-pdf")
async def export_urgent_work_pdf(user: dict = Depends(get_current_user)):
    _check_urgent_view_perm(user)
    docs = await _fetch_urgent_docs(user)
    headers = ["Sr.", "Doc No", "Date", "Customer", "Mobile", "Service", "Operator", "Status", "Amount", "Balance", "Urgent Reason"]
    rows: List[List[Any]] = []
    for i, d in enumerate(docs, 1):
        rows.append([
            i,
            d.get("doc_no") or "",
            d.get("doc_date") or "",
            d.get("customer_name") or "",
            d.get("mobile") or "",
            d.get("service_name") or "",
            d.get("operator") or "",
            d.get("status") or "Pending",
            f"Rs. {float(d.get('amount') or 0):,.2f}",
            f"Rs. {float(d.get('balance') or 0):,.2f}",
            (d.get("urgent_reason") or "")[:120],
        ])
    total_balance = sum(float(d.get("balance") or 0) for d in docs)
    total_amount = sum(float(d.get("amount") or 0) for d in docs)
    totals = {
        "cols": {"amount": headers.index("Amount"), "balance": headers.index("Balance")},
        "values": {"amount": total_amount, "balance": total_balance},
        "records": len(docs),
    }
    subtitle = f"Urgent applications flagged by customers  •  Records: {len(docs)}  •  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    pdf = _write_pdf("SHREE SAMARTH CONSULTANCY — Urgent Work List", subtitle, headers, rows, totals=totals)
    filename = f"urgent-work-{datetime.now().strftime('%Y%m%d-%H%M%S')}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@api.patch("/receipts/{item_id}/status")
async def patch_receipt_status(item_id: str, body: Dict[str, Any], user: dict = Depends(get_current_user)):
    status = body.get("status")
    if status not in STATUSES:
        raise HTTPException(400, f"Invalid status. Must be one of {STATUSES}")
    doc = await db.receipts.find_one({"id": item_id})
    if not doc:
        raise HTTPException(404, "Receipt not found")
    # If moving to Delivered, require a collector name (either already saved on doc or supplied now)
    incoming_collector = (body.get("collector_name") or "").strip()
    existing_collector = (doc.get("collector_name") or "").strip()
    if status == "Delivered" and not existing_collector and not incoming_collector:
        raise HTTPException(400, "Collector name is required before marking as Delivered")
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
    update: Dict[str, Any] = {"status": status}
    if status == "In Progress" and not doc.get("in_progress_date"):
        update["in_progress_date"] = today
    if status == "Completed" and not doc.get("completed_date"):
        update["completed_date"] = today
    if status == "Delivered" and not doc.get("delivered_date"):
        update["delivered_date"] = today
    # If a fresh collector was supplied and none was on file yet, save it now (locked)
    if incoming_collector and not existing_collector:
        update["collector_name"] = incoming_collector
        update["collector_saved_at"] = now_iso()
        update["collector_saved_by"] = user.get("name") or user.get("email")
    await db.receipts.update_one({"id": item_id}, {"$set": update})
    doc = await db.receipts.find_one({"id": item_id})
    return clean_doc(doc)

# ---------- OUTSTANDING BALANCES ----------
@api.get("/customers/{cust_id}/outstanding")
async def customer_outstanding(cust_id: str, user: dict = Depends(get_current_user)):
    query: Dict[str, Any] = {"customer_id": cust_id, "balance": {"$gt": 0}}
    query = branch_scope_query(user, query)
    docs = await db.receipts.find(query).sort("doc_date", -1).to_list(500)
    return [clean_doc(d) for d in docs]

@api.get("/receipts/search-outstanding")
async def search_outstanding(q: str = "", user: dict = Depends(get_current_user)):
    """Search receipts with outstanding balance by customer name or mobile."""
    if not q:
        return []
    query: Dict[str, Any] = {
        "balance": {"$gt": 0},
        "$or": [
            {"customer_name": {"$regex": q, "$options": "i"}},
            {"mobile": {"$regex": q, "$options": "i"}},
            {"doc_no": {"$regex": q, "$options": "i"}},
        ]
    }
    query = branch_scope_query(user, query)
    docs = await db.receipts.find(query).sort("doc_date", -1).limit(50).to_list(50)
    return [clean_doc(d) for d in docs]

class BalancePayment(BaseModel):
    parent_doc_id: str
    paid_amount: float
    payment_type: Optional[str] = ""
    doc_date: Optional[str] = None
    remark: Optional[str] = ""

@api.post("/receipts/balance-payment")
async def create_balance_payment(body: BalancePayment, user: dict = Depends(get_current_user)):
    parent = await db.receipts.find_one({"id": body.parent_doc_id})
    if not parent:
        raise HTTPException(404, "Original service not found")
    outstanding = float(parent.get("balance") or 0)
    if outstanding <= 0:
        raise HTTPException(400, "No outstanding balance on this service")
    paid = float(body.paid_amount or 0)
    if paid <= 0:
        raise HTTPException(400, "Paid amount must be greater than zero")
    if paid > outstanding + 0.01:
        raise HTTPException(400, f"Paid amount cannot exceed outstanding balance (₹{outstanding:.2f})")

    # Update parent balance
    new_balance = max(0.0, outstanding - paid)
    new_paid = float(parent.get("paid_amount") or 0) + paid
    await db.receipts.update_one(
        {"id": parent["id"]},
        {"$set": {"balance": new_balance, "paid_amount": new_paid}},
    )

    # Create a linked payment receipt
    doc = {
        "id": new_id(),
        "doc_no": (await _next_doc_no()).replace("CSC/", "CSC/R/"),
        "doc_date": body.doc_date or datetime.now(timezone.utc).date().isoformat(),
        "type": "Receipt",
        "parent_doc_id": parent["id"],
        "parent_doc_no": parent.get("doc_no"),
        "customer_id": parent.get("customer_id", ""),
        "customer_name": parent.get("customer_name", ""),
        "mobile": parent.get("mobile", ""),
        "service_id": parent.get("service_id", ""),
        "service_name": parent.get("service_name", ""),
        "agent_id": parent.get("agent_id", ""),
        "agent_name": parent.get("agent_name", ""),
        "branch_id": parent.get("branch_id", ""),
        "branch_name": parent.get("branch_name", ""),
        "payment_type": body.payment_type or "",
        "amount": paid,
        "advance": 0.0,
        "paid_amount": paid,
        "balance": new_balance,
        "remark_1": body.remark or "",
        "status": "Delivered" if new_balance == 0 else "Completed",
        "active": True,
        "operator": user.get("name") or user.get("email"),
        "created_at": now_iso(),
    }
    await db.receipts.insert_one(doc.copy())
    return {"payment": clean_doc(doc), "parent_new_balance": new_balance}

# ---------- BULK EXCEL IMPORT ----------
@api.post("/import/{resource}")
async def import_excel(resource: str, request: Request, admin: dict = Depends(require_admin)):
    from openpyxl import load_workbook
    from fastapi import UploadFile
    form = await request.form()
    file = form.get("file")
    if not file or not hasattr(file, "read"):
        raise HTTPException(400, "No file uploaded")
    content = await file.read()
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as e:
        raise HTTPException(400, f"Invalid Excel file: {e}")
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if len(rows) < 2:
        raise HTTPException(400, "Excel is empty")
    headers = [str(h or "").strip().lower().replace(" ", "_") for h in rows[0]]

    if resource == "customers":
        col_map = {"account": "account", "name": "account", "customer": "account",
                   "mobile": "mobile", "mobile_number": "mobile", "phone": "mobile",
                   "email": "email", "gst": "gst", "pan": "pan", "fssai": "fssai",
                   "cin": "cin", "owner": "owner", "display_name": "display_name",
                   "address": "address"}
        col = "customers"
    elif resource == "agents":
        col_map = {"name": "name", "agent": "name", "mobile": "mobile", "mobile_number": "mobile",
                   "phone": "mobile", "email": "email"}
        col = "agents"
    else:
        raise HTTPException(400, "Import supported only for 'customers' or 'agents'")

    inserted = 0
    skipped = 0
    errors: List[str] = []
    for idx, row in enumerate(rows[1:], start=2):
        record: Dict[str, Any] = {}
        for h, v in zip(headers, row):
            k = col_map.get(h)
            if k and v is not None:
                record[k] = str(v).strip() if not isinstance(v, (int, float)) else v
        # Required field
        key_field = "account" if resource == "customers" else "name"
        if not record.get(key_field):
            skipped += 1
            continue
        # Mobile validation
        mobile = str(record.get("mobile") or "").strip().replace(" ", "")
        if mobile:
            mobile = "".join(ch for ch in mobile if ch.isdigit())[-10:]
            if len(mobile) != 10:
                errors.append(f"Row {idx}: invalid mobile — {record.get('mobile')}")
                skipped += 1
                continue
            record["mobile"] = mobile
        record["id"] = new_id()
        record["active"] = True
        record["created_at"] = now_iso()
        await db[col].insert_one(record)
        inserted += 1

    return {"inserted": inserted, "skipped": skipped, "errors": errors[:20]}

# ---------- WEBSITE INQUIRIES (Public Contact Form) ----------
class InquiryCreate(BaseModel):
    name: str
    mobile: str
    email: Optional[str] = ""
    service: Optional[str] = ""
    message: Optional[str] = ""

@api.post("/inquiries")
async def create_inquiry(body: InquiryCreate):
    """Public — no auth required. Receives contact-form submissions from the website."""
    name = (body.name or "").strip()
    mobile = "".join(ch for ch in (body.mobile or "") if ch.isdigit())
    if not name or len(mobile) < 10:
        raise HTTPException(400, "Name and 10-digit mobile are required")
    doc = {
        "id": new_id(),
        "name": name,
        "mobile": mobile[:10],
        "email": (body.email or "").strip(),
        "service": (body.service or "").strip(),
        "message": (body.message or "").strip(),
        "status": "new",
        "created_at": now_iso(),
    }
    await db.inquiries.insert_one(doc.copy())
    logger.info(f"Inquiry received from {name} ({mobile}) — {body.service}")
    return {"ok": True, "id": doc["id"]}

@api.get("/inquiries")
async def list_inquiries(status: Optional[str] = None, user: dict = Depends(get_current_user)):
    if user.get("role") not in ("admin", "manager", "branch"):
        raise HTTPException(403, "Admin/Manager only")
    query: Dict[str, Any] = {}
    if status and status != "all":
        query["status"] = status
    docs = await db.inquiries.find(query).sort("created_at", -1).to_list(500)
    return [clean_doc(d) for d in docs]

@api.patch("/inquiries/{item_id}")
async def update_inquiry(item_id: str, body: Dict[str, Any], user: dict = Depends(get_current_user)):
    if user.get("role") not in ("admin", "manager", "branch"):
        raise HTTPException(403, "Admin/Manager only")
    status = (body or {}).get("status")
    if status not in ("new", "contacted", "closed"):
        raise HTTPException(400, "Invalid status")
    await db.inquiries.update_one({"id": item_id}, {"$set": {"status": status, "updated_at": now_iso()}})
    return {"ok": True}


def _fetch_inquiries_for_export(status: Optional[str]):
    query: Dict[str, Any] = {}
    if status and status != "all":
        query["status"] = status
    return query


@api.get("/inquiries/export")
async def export_inquiries_xlsx(status: Optional[str] = None, user: dict = Depends(get_current_user)):
    if user.get("role") not in ("admin", "manager", "branch"):
        raise HTTPException(403, "Admin/Manager only")
    query = _fetch_inquiries_for_export(status)
    docs = await db.inquiries.find(query).sort("created_at", -1).to_list(length=None)
    headers = ["Sr.", "Received", "Name", "Mobile", "Email", "Service", "Message", "Status"]
    rows: List[List[Any]] = []
    for i, d in enumerate(docs, 1):
        rows.append([
            i,
            _fmt_saved_at(d.get("created_at", "")),
            d.get("name") or "",
            d.get("mobile") or "",
            d.get("email") or "",
            d.get("service") or "",
            (d.get("message") or "")[:500],
            (d.get("status") or "new").upper(),
        ])
    if rows:
        rows.append(["", "", "", "", "", "", f"{len(docs)} inquiries", ""])
    xlsx = _write_xlsx("Website Inquiries", headers, rows)
    filename = f"inquiries-{status or 'all'}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.xlsx"
    return StreamingResponse(
        io.BytesIO(xlsx),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@api.get("/inquiries/export-pdf")
async def export_inquiries_pdf(status: Optional[str] = None, user: dict = Depends(get_current_user)):
    if user.get("role") not in ("admin", "manager", "branch"):
        raise HTTPException(403, "Admin/Manager only")
    query = _fetch_inquiries_for_export(status)
    docs = await db.inquiries.find(query).sort("created_at", -1).to_list(length=None)
    headers = ["Sr.", "Received", "Name", "Mobile", "Email", "Service", "Message", "Status"]
    rows: List[List[Any]] = []
    for i, d in enumerate(docs, 1):
        rows.append([
            i,
            _fmt_saved_at(d.get("created_at", "")),
            d.get("name") or "",
            d.get("mobile") or "",
            d.get("email") or "",
            d.get("service") or "",
            (d.get("message") or "")[:120],
            (d.get("status") or "new").upper(),
        ])
    subtitle = f"Website contact-form leads  •  Status: {status or 'all'}  •  Records: {len(docs)}  •  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    pdf = _write_pdf("SHREE SAMARTH CONSULTANCY — Website Inquiries", subtitle, headers, rows)
    filename = f"inquiries-{status or 'all'}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

# ---------- FOLLOW-UPS ----------
# Tracks staff conversations with customers for pending balances / promised payments.
# One entry per receipt_id. Every note appended to `history`.
# Auto-closes when the linked receipt balance hits 0.

def _can_view_followups(user: dict) -> bool:
    return user.get("role") in ("admin", "manager", "branch") or user_has_perm(user, "Receipt", "view")


@api.get("/follow-ups")
async def list_follow_ups(
    status: Optional[str] = "pending",  # pending | closed | all
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    if not _can_view_followups(user):
        raise HTTPException(403, "Not permitted")
    query: Dict[str, Any] = {}
    if status and status != "all":
        query["status"] = status
    if date_from or date_to:
        d = {}
        if date_from: d["$gte"] = date_from
        if date_to: d["$lte"] = date_to
        query["follow_up_date"] = d
    query = branch_scope_query(user, query)
    docs = await db.follow_ups.find(query).sort("follow_up_date", 1).to_list(length=None)
    return [clean_doc(d) for d in docs]


class FollowUpBody(BaseModel):
    receipt_id: str
    follow_up_date: str            # YYYY-MM-DD — next contact date
    note: str                      # what the customer said this time


@api.post("/follow-ups/upsert")
async def upsert_follow_up(body: FollowUpBody, user: dict = Depends(get_current_user)):
    """Create a new follow-up for a receipt OR append a new note to an existing one."""
    if not _can_view_followups(user):
        raise HTTPException(403, "Not permitted")
    if not body.receipt_id or not body.follow_up_date:
        raise HTTPException(400, "receipt_id and follow_up_date are required")

    receipt = await db.receipts.find_one({"id": body.receipt_id})
    if not receipt:
        raise HTTPException(404, "Receipt not found")

    now = now_iso()
    actor = user.get("name") or user.get("email") or "?"
    entry = {"date": now, "follow_up_date": body.follow_up_date, "note": body.note or "", "by": actor}

    existing = await db.follow_ups.find_one({"receipt_id": body.receipt_id})
    if existing:
        update = {
            "$push": {"history": entry},
            "$set": {
                "follow_up_date": body.follow_up_date,
                "last_note": body.note or "",
                "updated_at": now,
                "updated_by": actor,
                "balance": float(receipt.get("balance") or 0),
                "status": "pending" if float(receipt.get("balance") or 0) > 0 else "closed",
            },
        }
        await db.follow_ups.update_one({"id": existing["id"]}, update)
        return {"ok": True, "id": existing["id"], "appended": True}

    doc = {
        "id": new_id(),
        "receipt_id": body.receipt_id,
        "doc_no": receipt.get("doc_no"),
        "application_id": receipt.get("application_id") or receipt.get("doc_no"),
        "customer_name": receipt.get("customer_name") or "",
        "mobile": receipt.get("mobile") or "",
        "service_name": receipt.get("service_name") or "",
        "amount": float(receipt.get("amount") or 0),
        "balance": float(receipt.get("balance") or 0),
        "branch_id": receipt.get("branch_id") or "",
        "branch_name": receipt.get("branch_name") or "",
        "follow_up_date": body.follow_up_date,
        "last_note": body.note or "",
        "history": [entry],
        "status": "pending" if float(receipt.get("balance") or 0) > 0 else "closed",
        "created_at": now,
        "created_by": actor,
        "updated_at": now,
        "updated_by": actor,
    }
    await db.follow_ups.insert_one(doc.copy())
    return {"ok": True, "id": doc["id"], "appended": False}


async def _sync_followup_status_from_receipt(receipt_id: str):
    """Called on receipt balance changes — auto-close follow-up when paid."""
    rec = await db.receipts.find_one({"id": receipt_id})
    if not rec:
        return
    bal = float(rec.get("balance") or 0)
    new_status = "pending" if bal > 0 else "closed"
    await db.follow_ups.update_one(
        {"receipt_id": receipt_id},
        {"$set": {"balance": bal, "status": new_status, "updated_at": now_iso()}},
    )


@api.post("/follow-ups/sync/{receipt_id}")
async def sync_follow_up(receipt_id: str, user: dict = Depends(get_current_user)):
    if not _can_view_followups(user):
        raise HTTPException(403, "Not permitted")
    await _sync_followup_status_from_receipt(receipt_id)
    return {"ok": True}


def _fmt_fu_history(h: List[Dict[str, Any]]) -> str:
    lines = []
    for e in (h or [])[-5:]:
        try:
            d = e.get("date", "")[:10]
        except Exception:
            d = ""
        lines.append(f"[{d}] promised: {e.get('follow_up_date','')} — {e.get('note','')} ({e.get('by','')})")
    return " || ".join(lines)


@api.get("/follow-ups/export")
async def export_follow_ups_xlsx(
    status: Optional[str] = "pending",
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    if not _can_view_followups(user):
        raise HTTPException(403, "Not permitted")
    query: Dict[str, Any] = {}
    if status and status != "all":
        query["status"] = status
    if date_from or date_to:
        d = {}
        if date_from: d["$gte"] = date_from
        if date_to: d["$lte"] = date_to
        query["follow_up_date"] = d
    query = branch_scope_query(user, query)
    docs = await db.follow_ups.find(query).sort("follow_up_date", 1).to_list(length=None)
    headers = ["Sr.", "Customer", "Mobile", "Doc No", "Service", "Balance", "Next Follow-Up", "Last Note", "Status", "History (last 5)"]
    rows: List[List[Any]] = []
    for i, d in enumerate(docs, 1):
        rows.append([
            i,
            d.get("customer_name") or "",
            d.get("mobile") or "",
            d.get("doc_no") or "",
            d.get("service_name") or "",
            float(d.get("balance") or 0),
            d.get("follow_up_date") or "",
            (d.get("last_note") or "")[:300],
            (d.get("status") or "pending").upper(),
            _fmt_fu_history(d.get("history") or []),
        ])
    if rows:
        tot_bal = sum(float(x[5] or 0) for x in rows)
        rows.append(["", "TOTALS", "", "", "", tot_bal, "", "", f"{len(docs)} records", ""])
    xlsx = _write_xlsx("Follow-Ups", headers, rows)
    filename = f"follow-ups-{status or 'all'}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.xlsx"
    return StreamingResponse(
        io.BytesIO(xlsx),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@api.get("/follow-ups/export-pdf")
async def export_follow_ups_pdf(
    status: Optional[str] = "pending",
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    if not _can_view_followups(user):
        raise HTTPException(403, "Not permitted")
    query: Dict[str, Any] = {}
    if status and status != "all":
        query["status"] = status
    if date_from or date_to:
        d = {}
        if date_from: d["$gte"] = date_from
        if date_to: d["$lte"] = date_to
        query["follow_up_date"] = d
    query = branch_scope_query(user, query)
    docs = await db.follow_ups.find(query).sort("follow_up_date", 1).to_list(length=None)
    headers = ["Sr.", "Customer", "Mobile", "Doc No", "Service", "Balance", "Follow-Up", "Last Note", "Status"]
    rows: List[List[Any]] = []
    total_balance = 0.0
    for i, d in enumerate(docs, 1):
        bal = float(d.get("balance") or 0)
        total_balance += bal
        rows.append([
            i,
            d.get("customer_name") or "",
            d.get("mobile") or "",
            d.get("doc_no") or "",
            (d.get("service_name") or "")[:24],
            f"Rs. {bal:,.2f}",
            d.get("follow_up_date") or "",
            (d.get("last_note") or "")[:80],
            (d.get("status") or "pending").upper(),
        ])
    totals = {
        "cols": {"balance": 5},
        "values": {"balance": total_balance},
        "records": len(docs),
    }
    rng_label = f"{date_from or 'all'} → {date_to or 'all'}" if (date_from or date_to) else "all dates"
    subtitle = f"Customer follow-up log  •  Status: {status or 'all'}  •  Range: {rng_label}  •  Records: {len(docs)}  •  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    pdf = _write_pdf("SHREE SAMARTH CONSULTANCY — Follow-Up Report", subtitle, headers, rows, totals=totals)
    filename = f"follow-ups-{status or 'all'}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

# ---------- PUBLIC RECEIPT VIEW ----------
@api.get("/public/receipts/{item_id}")
async def public_receipt(item_id: str):
    """Public read-only receipt view for WhatsApp sharing. No auth required."""
    doc = await db.receipts.find_one({"id": item_id})
    if not doc:
        raise HTTPException(404, "Receipt not found")
    receipt = clean_doc(doc)

    # Issuer: branch if present else company
    issuer = None
    if receipt.get("branch_id"):
        b = await db.branches.find_one({"id": receipt["branch_id"]})
        if b:
            b = clean_doc(b)
            b.pop("password_hash", None)
            issuer = {
                "name": b.get("name") or "",
                "phone": b.get("phone") or "",
                "email": b.get("email") or "",
                "address": b.get("address") or "",
                "working_hours": b.get("working_hours") or "",
            }
    if not issuer:
        c = await db.company.find_one({"id": "company"})
        if c:
            c = clean_doc(c)
            issuer = {
                "name": c.get("company") or "SHREE SAMARTH CONSULTANCY",
                "phone": c.get("mobile") or c.get("phone") or "",
                "email": c.get("email") or "",
                "address": c.get("address") or "",
                "working_hours": c.get("working_hours") or "",
            }

    # Full receipt details (same information as the PDF the customer would get)
    safe = {
        "id": receipt["id"],
        "doc_no": receipt.get("doc_no"),
        "doc_date": receipt.get("doc_date"),
        "type": receipt.get("type"),
        "customer_name": receipt.get("customer_name"),
        "mobile": receipt.get("mobile"),
        "service_name": receipt.get("service_name"),
        "status": receipt.get("status"),
        "application_id": receipt.get("application_id"),
        "created_at": receipt.get("created_at"),
        # Financial
        "amount":       float(receipt.get("amount") or 0),
        "fee":          float(receipt.get("fee") or 0),
        "advance":      float(receipt.get("advance") or 0),
        "paid_amount":  float(receipt.get("paid_amount") or 0),
        "balance":      float(receipt.get("balance") or 0),
        "payment_type": receipt.get("payment_type") or "",
        # Assignment / tracking
        "agent_name":       receipt.get("agent_name") or "",
        "operator":         receipt.get("operator") or "",
        "supervisor":       receipt.get("supervisor") or "",
        "collector_name":   receipt.get("collector_name") or "",
        "in_progress_date": receipt.get("in_progress_date") or "",
        "completed_date":   receipt.get("completed_date") or "",
        "delivered_date":   receipt.get("delivered_date") or "",
        # Urgent flag
        "is_urgent":     bool(receipt.get("is_urgent")),
        "urgent_reason": receipt.get("urgent_reason") or "",
    }
    return {"receipt": safe, "issuer": issuer or {}}

# ---------- DAILY ASSIGNED / LOGIN SERVICE ----------
@api.get("/daily-assigned-service")
async def daily_assigned_service(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    rng: str = "Today",
    operator: Optional[str] = None,
    q: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    """Services assigned to an operator (or supervisor) during first-payment entry."""
    df, dt = _range_dates(rng, date_from, date_to)
    query: Dict[str, Any] = {"doc_date": {"$gte": df, "$lte": dt}, "type": "Service"}
    if operator and operator != "all":
        query["$or"] = [{"operator": operator}, {"supervisor": operator}]
    if q and q.strip():
        term = q.strip()
        query["$and"] = [{"$or": [
            {"customer_name": {"$regex": term, "$options": "i"}},
            {"mobile": {"$regex": term, "$options": "i"}},
            {"doc_no": {"$regex": term, "$options": "i"}},
            {"application_id": {"$regex": term, "$options": "i"}},
        ]}]
    query = branch_scope_query(user, query)
    if not operator or operator == "all":
        query = personal_scope_query(user, query)
    docs = await db.receipts.find(query).sort("created_at", -1).to_list(length=None)
    return [clean_doc(d) for d in docs]

@api.get("/daily-login-service")
async def daily_login_service(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    rng: str = "Today",
    operator: Optional[str] = None,
    q: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    """Assigned services actioned by the operator (or supervisor) — App ID entered + status In Progress."""
    df, dt = _range_dates(rng, date_from, date_to)
    query: Dict[str, Any] = {
        "doc_date": {"$gte": df, "$lte": dt},
        "type": "Service",
        "status": "In Progress",
        "application_id": {"$nin": [None, ""]},
    }
    if operator and operator != "all":
        query["$or"] = [{"operator": operator}, {"supervisor": operator}]
    if q and q.strip():
        term = q.strip()
        query["$and"] = [{"$or": [
            {"customer_name": {"$regex": term, "$options": "i"}},
            {"mobile": {"$regex": term, "$options": "i"}},
            {"doc_no": {"$regex": term, "$options": "i"}},
            {"application_id": {"$regex": term, "$options": "i"}},
        ]}]
    query = branch_scope_query(user, query)
    if not operator or operator == "all":
        query = personal_scope_query(user, query)
    docs = await db.receipts.find(query).sort("created_at", -1).to_list(length=None)
    return [clean_doc(d) for d in docs]

@api.get("/counts/workload")
async def workload_counts(user: dict = Depends(get_current_user)):
    """Return the operator's own pending + in-progress workload counts.
    Admin & branch see the full scope; others see work where they are Operator OR Supervisor."""
    assigned_q: Dict[str, Any] = {"type": "Service", "status": "Pending"}
    login_q: Dict[str, Any] = {"type": "Service", "status": "In Progress", "application_id": {"$nin": [None, ""]}}
    assigned_q = branch_scope_query(user, assigned_q)
    login_q = branch_scope_query(user, login_q)
    assigned_q = personal_scope_query(user, assigned_q)
    login_q = personal_scope_query(user, login_q)
    return {
        "assigned_pending": await db.receipts.count_documents(assigned_q),
        "login_in_progress": await db.receipts.count_documents(login_q),
    }

# ---------- Root ----------
@api.get("/")

# ---------- BANKS (Master) ----------
class Bank(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=new_id)
    name: str
    account_number: Optional[str] = ""
    ifsc: Optional[str] = ""
    branch: Optional[str] = ""
    active: bool = True
    created_at: str = Field(default_factory=now_iso)

@api.get("/banks")
async def list_banks(user: dict = Depends(get_current_user)):
    docs = await db.banks.find({}).sort("name", 1).to_list(200)
    return [clean_doc(d) for d in docs]

@api.post("/banks")
async def create_bank(body: Bank, user: dict = Depends(require_admin)):
    doc = body.model_dump()
    await db.banks.insert_one(doc.copy())
    return clean_doc(doc)

@api.put("/banks/{item_id}")
async def update_bank(item_id: str, body: Bank, user: dict = Depends(require_admin)):
    doc = body.model_dump(); doc["id"] = item_id
    await db.banks.update_one({"id": item_id}, {"$set": doc}, upsert=True)
    return clean_doc(doc)

@api.delete("/banks/{item_id}")
async def delete_bank(item_id: str, user: dict = Depends(require_admin)):
    await db.banks.delete_one({"id": item_id})
    return {"ok": True}

# ---------- BANK TRANSACTIONS ----------
class BankTx(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=new_id)
    tx_type: str = "out"                # "out" = Payment for Service Fees | "in" = Bill Collection into bank
    tx_date: str = Field(default_factory=lambda: datetime.now(timezone.utc).date().isoformat())
    bank_id: Optional[str] = ""
    bank_name: Optional[str] = ""
    debit_name: Optional[str] = ""      # OUT: source bank/account name
    credit_name: Optional[str] = ""     # OUT: destination (vendor)
    amount: float = 0.0
    payment_type: Optional[str] = ""
    operator: Optional[str] = ""
    # IN-specific
    receipt_id: Optional[str] = ""
    doc_no: Optional[str] = ""
    service_name: Optional[str] = ""
    assigned_person: Optional[str] = ""
    remark: Optional[str] = ""
    created_at: str = Field(default_factory=now_iso)
    created_by: Optional[str] = ""

@api.get("/bank-transactions")
async def list_bank_tx(
    tx_type: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    q: Dict[str, Any] = {}
    if tx_type in ("in", "out"): q["tx_type"] = tx_type
    if date_from and date_to:
        q["tx_date"] = {"$gte": date_from, "$lte": date_to}
    docs = await db.bank_transactions.find(q).sort("created_at", -1).to_list(length=None)
    return [clean_doc(d) for d in docs]

@api.post("/bank-transactions")
async def create_bank_tx(body: BankTx, user: dict = Depends(get_current_user)):
    doc = body.model_dump()
    doc["created_by"] = user.get("name") or user.get("email") or ""
    await db.bank_transactions.insert_one(doc.copy())
    return clean_doc(doc)

@api.delete("/bank-transactions/{item_id}")
async def delete_bank_tx(item_id: str, user: dict = Depends(require_admin)):
    await db.bank_transactions.delete_one({"id": item_id})
    return {"ok": True}

@api.get("/receipts/lookup/by-doc-no")
async def receipt_lookup(doc_no: str, user: dict = Depends(get_current_user)):
    """Auto-fetch service_name + operator (assigned person) when user picks a Bill No.
    Accepts either the full doc_no ('CSC/2026/0020') or the short trailing number ('0020')."""
    d = None
    if "/" in doc_no:
        q = {"doc_no": doc_no}
        q = branch_scope_query(user, q)
        d = await db.receipts.find_one(q)
    else:
        # Short form — regex match trailing segment
        import re
        pattern = re.compile(f"/{re.escape(doc_no)}$")
        q = {"doc_no": pattern}
        q = branch_scope_query(user, q)
        d = await db.receipts.find_one(q)
    if not d:
        raise HTTPException(404, "Bill/Receipt not found")
    d = clean_doc(d)
    return {
        "id": d.get("id"), "doc_no": d.get("doc_no"), "customer_name": d.get("customer_name"),
        "service_name": d.get("service_name"), "assigned_person": d.get("operator") or "",
        "amount": float(d.get("amount") or 0), "balance": float(d.get("balance") or 0),
    }

def _short_bill(v):
    return _short_doc_no(v) if v else "—"

def _fmt_saved_at(iso_str: Optional[str]) -> str:
    """Format ISO timestamp to 'YYYY-MM-DD HH:MM:SS' (IST). Falls back to raw string."""
    if not iso_str: return ""
    try:
        s = str(iso_str).replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        ist = dt.astimezone(timezone(timedelta(hours=5, minutes=30)))
        return ist.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(iso_str)

@api.get("/bank-transactions/export")
async def export_bank_tx_excel(
    tx_type: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    q: Dict[str, Any] = {}
    if tx_type in ("in", "out"): q["tx_type"] = tx_type
    if date_from and date_to: q["tx_date"] = {"$gte": date_from, "$lte": date_to}
    docs = await db.bank_transactions.find(q).sort("tx_date", -1).to_list(length=None)
    if tx_type == "out":
        headers_row = ["Sr. No", "Date", "Saved At", "Bank", "Debit From", "Credit To", "Amount", "Payment Type", "Operator"]
        rows = [[i+1, d.get("tx_date",""), _fmt_saved_at(d.get("created_at","")), d.get("bank_name",""), d.get("debit_name",""), d.get("credit_name",""), float(d.get("amount",0)), d.get("payment_type",""), d.get("operator") or d.get("created_by","")] for i, d in enumerate(docs)]
        amt_idx = 6
    elif tx_type == "in":
        headers_row = ["Sr. No", "Date", "Saved At", "Bank", "Bill No", "Service", "Assigned To", "Amount", "Operator"]
        rows = [[i+1, d.get("tx_date",""), _fmt_saved_at(d.get("created_at","")), d.get("bank_name",""), _short_bill(d.get("doc_no","")), d.get("service_name",""), d.get("assigned_person",""), float(d.get("amount",0)), d.get("operator") or d.get("created_by","")] for i, d in enumerate(docs)]
        amt_idx = 7
    else:
        headers_row = ["Sr. No", "Date", "Saved At", "Type", "Bank", "Bill/Vendor", "Amount", "Payment Type", "Operator"]
        rows = [[i+1, d.get("tx_date",""), _fmt_saved_at(d.get("created_at","")), ("IN" if d.get("tx_type")=="in" else "OUT"), d.get("bank_name",""), _short_bill(d.get("doc_no","")) if d.get("tx_type")=="in" else d.get("credit_name",""), float(d.get("amount",0)), d.get("payment_type",""), d.get("operator") or d.get("created_by","")] for i, d in enumerate(docs)]
        amt_idx = 6
    total = sum(float(d.get("amount",0)) for d in docs)
    totals_row = [""] * len(headers_row)
    totals_row[0] = "TOTAL AMOUNT"
    totals_row[amt_idx] = total
    rows.append(totals_row)
    xlsx = _write_xlsx("bank-transactions", headers_row, rows)
    df = date_from or "all"; dt = date_to or "all"
    filename = f"bank-{tx_type or 'all'}-{df}_to_{dt}.xlsx"
    return StreamingResponse(io.BytesIO(xlsx), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f"attachment; filename={filename}"})

@api.get("/bank-transactions/export-pdf")
async def export_bank_tx_pdf(
    tx_type: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    q: Dict[str, Any] = {}
    if tx_type in ("in", "out"): q["tx_type"] = tx_type
    if date_from and date_to: q["tx_date"] = {"$gte": date_from, "$lte": date_to}
    docs = await db.bank_transactions.find(q).sort("tx_date", -1).to_list(length=None)
    if tx_type == "out":
        headers_row = ["Sr. No", "Date", "Saved At", "Bank", "Debit From", "Credit To", "Amount", "Payment", "Operator"]
        rows = [[i+1, d.get("tx_date",""), _fmt_saved_at(d.get("created_at","")), d.get("bank_name",""), d.get("debit_name",""), d.get("credit_name",""), f"Rs. {float(d.get('amount',0)):,.2f}", d.get("payment_type",""), d.get("operator") or d.get("created_by","")] for i, d in enumerate(docs)]
        amt_idx = 6
    elif tx_type == "in":
        headers_row = ["Sr. No", "Date", "Saved At", "Bank", "Bill No", "Service", "Assigned", "Amount", "Operator"]
        rows = [[i+1, d.get("tx_date",""), _fmt_saved_at(d.get("created_at","")), d.get("bank_name",""), _short_bill(d.get("doc_no","")), d.get("service_name",""), d.get("assigned_person",""), f"Rs. {float(d.get('amount',0)):,.2f}", d.get("operator") or d.get("created_by","")] for i, d in enumerate(docs)]
        amt_idx = 7
    else:
        headers_row = ["Sr. No", "Date", "Saved At", "Type", "Bank", "Bill/Vendor", "Amount", "Payment", "Operator"]
        rows = [[i+1, d.get("tx_date",""), _fmt_saved_at(d.get("created_at","")), ("IN" if d.get("tx_type")=="in" else "OUT"), d.get("bank_name",""), _short_bill(d.get("doc_no","")) if d.get("tx_type")=="in" else d.get("credit_name",""), f"Rs. {float(d.get('amount',0)):,.2f}", d.get("payment_type",""), d.get("operator") or d.get("created_by","")] for i, d in enumerate(docs)]
        amt_idx = 6
    total = sum(float(d.get("amount",0)) for d in docs)
    totals_row = [""] * len(headers_row)
    totals_row[0] = "TOTAL AMOUNT"
    totals_row[amt_idx] = f"Rs. {total:,.2f}"
    rows.append(totals_row)
    df = date_from or "all"; dt = date_to or "all"
    subtitle = f"Range: {df} to {dt}  •  Type: {tx_type or 'All'}  •  Records: {len(docs)}  •  Total: Rs. {total:,.2f}"
    pdf = _write_pdf("SHREE SAMARTH CONSULTANCY — Bank Transactions Report", subtitle, headers_row, rows)
    filename = f"bank-{tx_type or 'all'}-{df}_to_{dt}.pdf"
    return StreamingResponse(io.BytesIO(pdf), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})

async def root():
    return {"app": "SHREE SAMARTH CONSULTANCY CRM", "status": "ok"}

# ---------- Startup ----------
@app.on_event("startup")
async def startup():
    await db.users.create_index("email", unique=True)
    await db.customers.create_index("account")
    await db.receipts.create_index("doc_date")

    # One-time migration: rename permission key "Master" -> "Payment Types"
    try:
        for coll in (db.users, db.branches, db.role_templates):
            await coll.update_many(
                {"permissions.Master": {"$exists": True}},
                {"$rename": {"permissions.Master": "permissions.Payment Types"}},
            )
    except Exception as _e:
        logger.warning(f"perm rename migration skipped: {_e}")

    admin_email = os.environ.get("ADMIN_EMAIL", "digital2csc@gmail.com").lower()
    admin_password = os.environ.get("ADMIN_PASSWORD", "laptopM@459")
    existing = await db.users.find_one({"email": admin_email})
    if existing is None:
        await db.users.insert_one({
            "id": new_id(),
            "name": "Administrator",
            "email": admin_email,
            "password_hash": hash_password(admin_password),
            "role": "admin",
            "phone": "",
            "active": True,
            "permissions": {m: {a: True for a in ACTIONS} for m in MODULES},
            "created_at": now_iso(),
        })
        logger.info(f"Seeded admin user: {admin_email}")
    else:
        if not verify_password(admin_password, existing.get("password_hash", "")):
            await db.users.update_one(
                {"email": admin_email},
                {"$set": {"password_hash": hash_password(admin_password)}},
            )
    # Seed some default payment types if empty
    if await db.payment_types.count_documents({}) == 0:
        for i, name in enumerate(["CASH", "UPI", "PHONE PAY", "GPAY", "SIR GPAY"]):
            await db.payment_types.insert_one({
                "id": new_id(), "payment_type": name, "code": "",
                "abbreviation": "", "sort_order": i, "active": True,
                "created_at": now_iso(),
            })
    # Seed a default company
    if await db.company.find_one({"id": "company"}) is None:
        await db.company.insert_one(Company().model_dump())
    # Seed a default branch
    if await db.branches.count_documents({}) == 0:
        await db.branches.insert_one({
            "id": new_id(), "name": "MAIN BRANCH", "code": "MAIN",
            "address": "", "phone": "", "active": True,
            "created_at": now_iso(),
        })

@app.on_event("shutdown")
async def shutdown():
    client.close()

app.include_router(api)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=[o.strip() for o in os.environ.get("CORS_ORIGINS", FRONTEND_URL).split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)
