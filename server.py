from fastapi import FastAPI, APIRouter, HTTPException, Depends, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta, timezone
from bson import ObjectId
import hashlib
import jwt
from enum import Enum

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env', override=False)

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# JWT Configuration
JWT_SECRET = os.environ.get('JWT_SECRET', 'pulmonary-rehab-secret-key-2025-mdt')
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_DAYS = 30

# Security
security = HTTPBearer(auto_error=False)

# Create the main app
app = FastAPI(title="Pulmonary Rehabilitation MDT System")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ============= ENUMS =============

class UserRole(str, Enum):
    CONSULTANT = "Consultant"
    NURSE = "Nurse"
    PT = "PT"  # Physical Therapist
    RT = "RT"  # Respiratory Therapist
    NUTRITIONIST = "Nutritionist"
    ADMIN = "Admin"

class PatientStatus(str, Enum):
    ACTIVE = "Active"
    COMPLETED = "Completed"
    FOLLOW_UP = "Follow-up"

class EligibilityStatus(str, Enum):
    PENDING_MDT = "Pending MDT"
    APPROVED = "Approved"
    REJECTED = "Rejected"

class MDTStatus(str, Enum):
    SCHEDULED = "Scheduled"
    COMPLETED = "Completed"

class MDTDecision(str, Enum):
    ELIGIBLE = "Eligible"
    NOT_ELIGIBLE = "Not Eligible"
    DEFERRED = "Deferred"

class Discipline(str, Enum):
    MEDICAL = "Medical"
    NURSING = "Nursing"
    PT = "PT"
    RT = "RT"
    NUTRITION = "Nutrition"

# ============= HELPER FUNCTIONS =============

def serialize_doc(doc):
    """Convert MongoDB document to JSON-serializable format"""
    if doc is None:
        return None
    if '_id' in doc:
        doc['id'] = str(doc['_id'])
        del doc['_id']
    return doc

def hash_password(password: str) -> str:
    salt = "pulmonary-rehab-salt-mdt"
    return hashlib.sha256(f"{password}{salt}".encode()).hexdigest()

def verify_password(password: str, hashed: str) -> bool:
    return hash_password(password) == hashed

def create_token(user_id: str, username: str, role: str) -> str:
    payload = {
        "user_id": user_id,
        "username": username,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(days=JWT_EXPIRATION_DAYS),
        "iat": datetime.now(timezone.utc)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def decode_token(token: str) -> Optional[Dict]:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None

def get_discipline_from_role(role: str) -> str:
    """Map user role to discipline for notes"""
    role_discipline_map = {
        "Consultant": "Medical",
        "Nurse": "Nursing",
        "PT": "PT",
        "RT": "RT",
        "Nutritionist": "Nutrition",
        "Admin": "Medical"
    }
    return role_discipline_map.get(role, "Medical")

# ============= AUTH DEPENDENCY =============

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    payload = decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    
    user = await db.users.find_one({"_id": ObjectId(payload["user_id"])})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    
    return serialize_doc(user)

async def require_roles(allowed_roles: List[str]):
    """Factory for role-based access control"""
    async def role_checker(user = Depends(get_current_user)):
        if user["role"] not in allowed_roles:
            raise HTTPException(status_code=403, detail=f"Access denied. Required roles: {', '.join(allowed_roles)}")
        return user
    return role_checker

# ============= AUDIT LOG HELPER =============

async def create_audit_log(user_id: str, hospital_id: str, action_type: str, patient_id: str = None, details: dict = None):
    """Create an audit log entry"""
    log_entry = {
        "user_id": user_id,
        "hospital_id": hospital_id,
        "action_type": action_type,
        "patient_id": patient_id,
        "details": details or {},
        "timestamp": datetime.now(timezone.utc)
    }
    await db.audit_logs.insert_one(log_entry)

# ============= MODELS =============

# Hospital Models
class HospitalCreate(BaseModel):
    name: str
    city: str
    region: Optional[str] = None

class Hospital(BaseModel):
    id: str
    name: str
    city: str
    region: Optional[str] = None

# User Models
class UserRegister(BaseModel):
    username: str
    password: str
    full_name: str
    role: str = "Nurse"
    hospital_ids: List[str] = []

class UserLogin(BaseModel):
    username: str
    password: str

class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    role: Optional[str] = None
    hospital_ids: Optional[List[str]] = None

class UserResponse(BaseModel):
    id: str
    username: str
    full_name: str
    role: str
    hospital_ids: List[str] = []
    current_hospital_id: Optional[str] = None
    current_hospital_name: Optional[str] = None
    created_at: datetime

# Patient Models - Support both simple and full assessment
class PatientCreate(BaseModel):
    # Simple fields (for quick patient add)
    full_name: Optional[str] = None
    mrn: Optional[str] = None
    hospital_id: str
    status: str = "Active"
    eligibility_status: str = "Pending MDT"
    diagnosis: Optional[str] = None
    notes: Optional[str] = None
    
    # Full assessment fields (for comprehensive form)
    demographics: Optional[Dict[str, Any]] = None
    eligible_diagnoses: Optional[Dict[str, Any]] = None
    functional_capacity_criteria: Optional[Dict[str, Any]] = None
    high_priority_criteria: Optional[Dict[str, Any]] = None
    exclusion_criteria: Optional[Dict[str, Any]] = None
    referral_workup: Optional[Dict[str, Any]] = None
    pulmonary_function_tests: Optional[Dict[str, Any]] = None
    functional_scores: Optional[Dict[str, Any]] = None
    comorbidities_risk_factors: Optional[Dict[str, Any]] = None

class PatientUpdate(BaseModel):
    full_name: Optional[str] = None
    mrn: Optional[str] = None
    status: Optional[str] = None
    eligibility_status: Optional[str] = None
    demographics: Optional[Dict[str, Any]] = None
    diagnosis: Optional[str] = None
    notes: Optional[str] = None

# Assessment Models
class AssessmentCreate(BaseModel):
    patient_id: str
    discipline: str
    notes: str
    score: Optional[float] = None
    measurements: Optional[Dict[str, Any]] = None

# Team Notes Models
class TeamNoteCreate(BaseModel):
    patient_id: str
    note_text: str

# MDT Meeting Models
class MDTMeetingCreate(BaseModel):
    patient_id: str
    hospital_id: str
    meeting_date: str
    attendee_ids: List[str] = []

class MDTCommentCreate(BaseModel):
    meeting_id: str
    comment: str

class MDTDecisionUpdate(BaseModel):
    meeting_id: str
    final_decision: str

# ============= STARTUP EVENT =============

@app.on_event("startup")
async def startup_event():
    """Initialize database with default data"""
    # Create indexes (ignore errors if they already exist)
    try:
        await db.users.create_index("username", unique=True)
    except Exception as e:
        logger.info(f"Username index already exists or error: {e}")
    
    try:
        await db.patients.create_index("mrn")
        await db.patients.create_index("hospital_id")
        await db.audit_logs.create_index("timestamp")
    except Exception as e:
        logger.info(f"Index creation note: {e}")
    
    # Insert default hospitals if not exists
    hospitals_count = await db.hospitals.count_documents({})
    if hospitals_count == 0:
        default_hospitals = [
            {"_id": "kfh_baha", "name": "King Fahd Hospital – Al Baha", "city": "Al Baha", "region": "Al Baha"},
            {"_id": "kfgh_jeddah", "name": "King Fahd General Hospital – Jeddah", "city": "Jeddah", "region": "Makkah"},
            {"_id": "kfh_madinah", "name": "King Fahd Hospital – Madinah", "city": "Madinah", "region": "Madinah"},
            {"_id": "kfsh_dammam", "name": "King Fahd Specialist Hospital – Dammam", "city": "Dammam", "region": "Eastern"},
            {"_id": "kfch_jazan", "name": "King Fahd Central Hospital – Jazan", "city": "Jazan", "region": "Jazan"},
            {"_id": "ach_abha", "name": "Aseer Central Hospital – Abha", "city": "Abha", "region": "Aseer"},
            {"_id": "kfsh_buraidah", "name": "King Fahd Specialist Hospital – Buraidah", "city": "Buraidah", "region": "Qassim"},
            {"_id": "ksmc_riyadh", "name": "King Saud Medical City – Riyadh", "city": "Riyadh", "region": "Riyadh"},
            {"_id": "kfmc_riyadh", "name": "King Fahad Medical City – Riyadh", "city": "Riyadh", "region": "Riyadh"},
            {"_id": "kamc_makkah", "name": "King Abdullah Medical City – Makkah", "city": "Makkah", "region": "Makkah"},
            {"_id": "kfh_yanbu", "name": "King Fahd Hospital – Yanbu", "city": "Yanbu", "region": "Madinah"},
            {"_id": "kfmc_taif", "name": "King Faisal Medical Complex – Taif", "city": "Taif", "region": "Makkah"},
            {"_id": "kfsh_tabuk", "name": "King Fahd Specialist Hospital – Tabuk", "city": "Tabuk", "region": "Tabuk"},
            {"_id": "kssh_hail", "name": "King Salman Specialist Hospital – Hail", "city": "Hail", "region": "Hail"},
            {"_id": "kkh_najran", "name": "King Khalid Hospital – Najran", "city": "Najran", "region": "Najran"},
            {"_id": "pmah_sakaka", "name": "Prince Mutaib bin Abdulaziz Hospital – Sakaka", "city": "Sakaka", "region": "Al Jouf"},
            {"_id": "pamh_arar", "name": "Prince Abdulaziz bin Musaed Hospital – Arar", "city": "Arar", "region": "Northern Borders"},
            {"_id": "kfh_ahsa", "name": "King Fahd Hospital – Al Ahsa", "city": "Al Ahsa", "region": "Eastern"},
            {"_id": "qch_qatif", "name": "Qatif Central Hospital – Qatif", "city": "Qatif", "region": "Eastern"},
        ]
        await db.hospitals.insert_many(default_hospitals)
        logger.info("Inserted default hospitals")
    
    # Create default admin user if not exists
    admin_exists = await db.users.find_one({"username": "dr.saleh"})
    if not admin_exists:
        # Get all hospital IDs
        all_hospitals = await db.hospitals.find({}, {"_id": 1}).to_list(100)
        all_hospital_ids = [str(h["_id"]) for h in all_hospitals]
        
        admin_user = {
            "username": "dr.saleh",
            "password_hash": hash_password("Dr.Saleh"),
            "full_name": "Dr. Saleh",
            "role": "Admin",
            "hospital_ids": all_hospital_ids,
            "current_hospital_id": all_hospital_ids[0] if all_hospital_ids else None,
            "current_hospital_name": None,
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc)
        }
        await db.users.insert_one(admin_user)
        logger.info("Created default admin user: Dr.Saleh")
    else:
        # Update existing user to Admin role with all hospitals
        all_hospitals = await db.hospitals.find({}, {"_id": 1}).to_list(100)
        all_hospital_ids = [str(h["_id"]) for h in all_hospitals]
        await db.users.update_one(
            {"username": "dr.saleh"},
            {"$set": {"role": "Admin", "hospital_ids": all_hospital_ids}}
        )
        logger.info("Updated Dr.Saleh to Admin role")
    
    # Fix existing users with empty hospital_ids - assign all hospitals
    all_hospitals = await db.hospitals.find({}, {"_id": 1}).to_list(100)
    all_hospital_ids = [str(h["_id"]) for h in all_hospitals]
    
    result = await db.users.update_many(
        {"$or": [
            {"hospital_ids": {"$exists": False}},
            {"hospital_ids": []},
            {"hospital_ids": {"$size": 0}}
        ]},
        {"$set": {"hospital_ids": all_hospital_ids}}
    )
    if result.modified_count > 0:
        logger.info(f"Fixed {result.modified_count} users with empty hospital_ids")

# ============= HOSPITAL ENDPOINTS =============

@api_router.get("/hospitals")
async def get_hospitals():
    """Get all hospitals"""
    hospitals = await db.hospitals.find().to_list(100)
    result = []
    for h in hospitals:
        result.append({
            "id": str(h["_id"]),
            "name": h["name"],
            "city": h.get("city", ""),
            "region": h.get("region", "")
        })
    return result

@api_router.post("/hospitals")
async def create_hospital(hospital: HospitalCreate, user = Depends(get_current_user)):
    """Create a new hospital (Admin only)"""
    if user["role"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can create hospitals")
    
    hospital_dict = hospital.dict()
    result = await db.hospitals.insert_one(hospital_dict)
    hospital_dict["id"] = str(result.inserted_id)
    
    await create_audit_log(user["id"], None, "Hospital Created", details={"hospital_name": hospital.name})
    return hospital_dict

@api_router.get("/hospitals/{hospital_id}")
async def get_hospital(hospital_id: str):
    """Get hospital by ID"""
    hospital = await db.hospitals.find_one({"_id": hospital_id})
    if not hospital:
        # Try ObjectId
        try:
            hospital = await db.hospitals.find_one({"_id": ObjectId(hospital_id)})
        except:
            pass
    
    if not hospital:
        raise HTTPException(status_code=404, detail="Hospital not found")
    
    return {
        "id": str(hospital["_id"]),
        "name": hospital["name"],
        "city": hospital.get("city", ""),
        "region": hospital.get("region", "")
    }

# ============= AUTH ENDPOINTS =============

@api_router.post("/auth/register")
async def register_user(user_data: UserRegister):
    """Register a new user"""
    existing = await db.users.find_one({"username": user_data.username.lower()})
    if existing:
        raise HTTPException(status_code=400, detail="Username already exists")
    
    # Validate role
    valid_roles = ["Consultant", "Nurse", "PT", "RT", "Nutritionist", "Admin"]
    if user_data.role not in valid_roles:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of: {', '.join(valid_roles)}")
    
    # If no hospitals provided, assign all hospitals (default for new users)
    hospital_ids = user_data.hospital_ids
    if not hospital_ids:
        all_hospitals = await db.hospitals.find({}, {"_id": 1}).to_list(100)
        hospital_ids = [str(h["_id"]) for h in all_hospitals]
    
    user_dict = {
        "username": user_data.username.lower(),
        "password_hash": hash_password(user_data.password),
        "full_name": user_data.full_name,
        "role": user_data.role,
        "hospital_ids": hospital_ids,
        "current_hospital_id": hospital_ids[0] if hospital_ids else None,
        "current_hospital_name": None,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc)
    }
    
    result = await db.users.insert_one(user_dict)
    token = create_token(str(result.inserted_id), user_data.username.lower(), user_data.role)
    
    # Get hospital name if assigned
    hospital_name = None
    if user_dict["current_hospital_id"]:
        hospital = await db.hospitals.find_one({"_id": user_dict["current_hospital_id"]})
        if hospital:
            hospital_name = hospital["name"]
    
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": str(result.inserted_id),
            "username": user_data.username.lower(),
            "full_name": user_data.full_name,
            "role": user_data.role,
            "hospital_ids": hospital_ids,
            "current_hospital_id": user_dict["current_hospital_id"],
            "current_hospital_name": hospital_name,
            "created_at": user_dict["created_at"]
        }
    }

@api_router.post("/auth/login")
async def login_user(credentials: UserLogin):
    """Login user"""
    user = await db.users.find_one({"username": credentials.username.lower()})
    
    if not user or not verify_password(credentials.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    
    token = create_token(str(user["_id"]), user["username"], user["role"])
    
    # Get hospital name
    hospital_name = None
    current_hospital_id = user.get("current_hospital_id")
    if current_hospital_id:
        hospital = await db.hospitals.find_one({"_id": current_hospital_id})
        if hospital:
            hospital_name = hospital["name"]
    
    # Log login
    await create_audit_log(str(user["_id"]), current_hospital_id, "User Login")
    
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": str(user["_id"]),
            "username": user["username"],
            "full_name": user["full_name"],
            "role": user["role"],
            "hospital_ids": user.get("hospital_ids", []),
            "current_hospital_id": current_hospital_id,
            "current_hospital_name": hospital_name,
            "created_at": user["created_at"]
        }
    }

@api_router.get("/auth/me")
async def get_current_user_info(user = Depends(get_current_user)):
    """Get current user info"""
    hospital_name = None
    if user.get("current_hospital_id"):
        hospital = await db.hospitals.find_one({"_id": user["current_hospital_id"]})
        if hospital:
            hospital_name = hospital["name"]
    
    return {
        "id": user["id"],
        "username": user["username"],
        "full_name": user["full_name"],
        "role": user["role"],
        "hospital_ids": user.get("hospital_ids", []),
        "current_hospital_id": user.get("current_hospital_id"),
        "current_hospital_name": hospital_name,
        "created_at": user["created_at"]
    }

@api_router.post("/auth/select-hospital")
async def select_hospital(hospital_id: str, user = Depends(get_current_user)):
    """Select current hospital for session"""
    # Admin can access all hospitals
    if user["role"] != "Admin":
        if hospital_id not in user.get("hospital_ids", []):
            raise HTTPException(status_code=403, detail="You don't have access to this hospital")
    
    hospital = await db.hospitals.find_one({"_id": hospital_id})
    if not hospital:
        raise HTTPException(status_code=404, detail="Hospital not found")
    
    await db.users.update_one(
        {"_id": ObjectId(user["id"])},
        {"$set": {
            "current_hospital_id": hospital_id,
            "current_hospital_name": hospital["name"],
            "updated_at": datetime.now(timezone.utc)
        }}
    )
    
    return {
        "message": "Hospital selected successfully",
        "hospital_id": hospital_id,
        "hospital_name": hospital["name"]
    }

@api_router.post("/auth/logout")
async def logout_user():
    """Logout user"""
    return {"message": "Logged out successfully"}

# ============= USER MANAGEMENT ENDPOINTS =============

@api_router.get("/users")
async def get_users(hospital_id: Optional[str] = None, user = Depends(get_current_user)):
    """Get all users (filtered by hospital for non-admin)"""
    query = {}
    
    if user["role"] != "Admin":
        # Non-admin can only see users from their hospitals
        query["hospital_ids"] = {"$in": user.get("hospital_ids", [])}
    elif hospital_id:
        query["hospital_ids"] = hospital_id
    
    users = await db.users.find(query, {"password_hash": 0}).to_list(500)
    return [serialize_doc(u) for u in users]

@api_router.get("/users/{user_id}")
async def get_user(user_id: str, user = Depends(get_current_user)):
    """Get user by ID"""
    target_user = await db.users.find_one({"_id": ObjectId(user_id)}, {"password_hash": 0})
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")
    return serialize_doc(target_user)

@api_router.put("/users/{user_id}")
async def update_user(user_id: str, user_data: UserUpdate, user = Depends(get_current_user)):
    """Update user (Admin only)"""
    if user["role"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can update users")
    
    update_dict = {k: v for k, v in user_data.dict().items() if v is not None}
    update_dict["updated_at"] = datetime.now(timezone.utc)
    
    result = await db.users.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": update_dict}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    
    await create_audit_log(user["id"], user.get("current_hospital_id"), "User Updated", details={"target_user_id": user_id})
    
    updated_user = await db.users.find_one({"_id": ObjectId(user_id)}, {"password_hash": 0})
    return serialize_doc(updated_user)

# ============= PATIENT ENDPOINTS =============

@api_router.post("/patients")
async def create_patient(patient_data: PatientCreate, user = Depends(get_current_user)):
    """Create a new patient - supports both simple and full assessment formats"""
    # Verify hospital access
    if user["role"] != "Admin":
        if patient_data.hospital_id not in user.get("hospital_ids", []):
            raise HTTPException(status_code=403, detail="You don't have access to this hospital")
    
    # Determine if this is a full assessment or simple patient add
    is_full_assessment = patient_data.demographics is not None and patient_data.eligible_diagnoses is not None
    
    if is_full_assessment:
        # Full assessment format - calculate scores and eligibility
        demographics = patient_data.demographics or {}
        
        # Extract name from demographics
        full_name = f"{demographics.get('first_name', '')} {demographics.get('last_name', '')}".strip()
        if not full_name:
            full_name = "Unknown Patient"
        
        mrn = demographics.get('patient_id', '')
        
        # Calculate priority score based on MOH Guidelines
        priority_score = 0
        
        # 1. Respiratory Conditions (0-20 points) - from eligible diagnoses
        diagnoses = patient_data.eligible_diagnoses or {}
        if diagnoses.get('copd'):
            priority_score += 20  # COPD: Primary indication
        elif diagnoses.get('interstitial_lung_disease'):
            priority_score += 18  # Pulmonary Fibrosis: Strong indication
        elif diagnoses.get('bronchiectasis'):
            priority_score += 15  # Bronchiectasis: Moderate indication
        elif diagnoses.get('post_covid_lung_disease'):
            priority_score += 15  # Post-COVID Syndrome: Moderate indication
        elif diagnoses.get('severe_asthma'):
            priority_score += 12  # Severe Asthma
        elif diagnoses.get('pulmonary_hypertension'):
            priority_score += 10  # Pulmonary Hypertension
        elif diagnoses.get('pre_post_lung_surgery'):
            priority_score += 10  # Pre/Post Lung Surgery
        elif diagnoses.get('lung_transplant_candidate'):
            priority_score += 10  # Lung Transplant Candidate
        
        # 2. PFT scoring (0-12 points)
        pft = patient_data.pulmonary_function_tests or {}
        if pft.get('advanced_physiological_impairment'):
            priority_score += 6  # FEV₁ <40% with symptoms, severe restriction
        if pft.get('significant_gas_exchange_impairment'):
            priority_score += 4  # DLCO <40%, resting/exertional hypoxemia
        if pft.get('marked_lung_mechanics_abnormality'):
            priority_score += 2  # RV >150% with hyperinflation
        
        # 3. Functional Assessment (0-32 points)
        func_scores = patient_data.functional_scores or {}
        six_mwt = func_scores.get('six_mwt_meters')
        mmrc = func_scores.get('mmrc_dyspnea_score')
        cat = func_scores.get('cat_score')
        
        # 6MWT scoring
        if six_mwt is not None:
            if six_mwt < 300:
                priority_score += 18  # Severe limitation
            elif six_mwt < 400:
                priority_score += 12  # Moderate limitation
            elif six_mwt < 500:
                priority_score += 8   # Mild limitation
        
        # mMRC dyspnea scoring
        if mmrc is not None:
            if mmrc >= 3:
                priority_score += 10  # Severe dyspnea
            elif mmrc == 2:
                priority_score += 7   # Moderate dyspnea
        
        # CAT score
        if cat is not None:
            if cat >= 30:
                priority_score += 5   # Very high impact
        
        # 4. Comorbidities & Risk Factors (0-16 points)
        comorbidities = patient_data.comorbidities_risk_factors or {}
        if comorbidities.get('oxygen_therapy_required'):
            priority_score += 5  # Oxygen therapy required
        if comorbidities.get('exacerbations_gte_2_per_year'):
            priority_score += 3  # ≥2 exacerbations/year
        if comorbidities.get('depression_anxiety'):
            priority_score += 3  # Depression/anxiety present
        if comorbidities.get('musculoskeletal_limitations'):
            priority_score += 3  # Musculoskeletal limitations
        if comorbidities.get('stable_cardiac_disease'):
            priority_score += 2  # Stable cardiac disease
        if comorbidities.get('bmi_abnormal'):
            priority_score += 2  # BMI <18.5 or >35
        
        # Determine priority level based on MOH Guidelines
        # Maximum possible score: ~80 points
        # Critical: ≥50 (very high urgency)
        # High: ≥40 (meets eligibility threshold)
        # Medium: ≥25
        # Low: <25
        if priority_score >= 50:
            priority_level = "Critical"
        elif priority_score >= 40:
            priority_level = "High"
        elif priority_score >= 25:
            priority_level = "Medium"
        else:
            priority_level = "Low"
        
        # Check exclusion criteria
        exclusion = patient_data.exclusion_criteria or {}
        has_exclusion = any(exclusion.values())
        
        # Determine eligibility based on MOH Guidelines
        # Eligible = Score ≥ 40 + Has eligible diagnosis + No exclusion criteria
        eligible_diagnoses = patient_data.eligible_diagnoses or {}
        has_diagnosis = any(v for k, v in eligible_diagnoses.items() if k != 'other' and v) or bool(eligible_diagnoses.get('other'))
        
        if has_exclusion:
            eligibility = "Rejected"
            eligible = False
        elif has_diagnosis and priority_score >= 40:
            eligibility = "Approved"  # Meets eligibility threshold
            eligible = True
        elif has_diagnosis and priority_score >= 25:
            eligibility = "Pending MDT"  # Needs MDT review
            eligible = True  # Potentially eligible
        else:
            eligibility = "Pending MDT"
            eligible = False
        
        patient_dict = {
            "full_name": full_name,
            "mrn": mrn,
            "hospital_id": patient_data.hospital_id,
            "status": "Active",
            "eligibility_status": eligibility,
            "demographics": demographics,
            "eligible_diagnoses": patient_data.eligible_diagnoses,
            "functional_capacity_criteria": patient_data.functional_capacity_criteria,
            "high_priority_criteria": patient_data.high_priority_criteria,
            "exclusion_criteria": patient_data.exclusion_criteria,
            "referral_workup": patient_data.referral_workup,
            "pulmonary_function_tests": patient_data.pulmonary_function_tests,
            "functional_scores": patient_data.functional_scores,
            "comorbidities_risk_factors": patient_data.comorbidities_risk_factors,
            "notes": patient_data.notes,
            "assessment_result": {
                "priority_score": priority_score,
                "priority_level": priority_level,
                "eligible": eligible,
                "has_exclusion": has_exclusion,
            },
            "created_by": user["id"],
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc)
        }
    else:
        # Simple patient add format
        patient_dict = {
            "full_name": patient_data.full_name or "Unknown",
            "mrn": patient_data.mrn or "",
            "hospital_id": patient_data.hospital_id,
            "status": patient_data.status,
            "eligibility_status": patient_data.eligibility_status,
            "demographics": patient_data.demographics or {},
            "diagnosis": patient_data.diagnosis,
            "notes": patient_data.notes,
            "created_by": user["id"],
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc)
        }
    
    result = await db.patients.insert_one(patient_dict)
    patient_dict["id"] = str(result.inserted_id)
    if "_id" in patient_dict:
        del patient_dict["_id"]
    
    await create_audit_log(user["id"], patient_data.hospital_id, "Patient Created", str(result.inserted_id))
    
    return patient_dict

@api_router.get("/patients")
async def get_patients(
    hospital_id: Optional[str] = None,
    status: Optional[str] = None,
    eligibility_status: Optional[str] = None,
    user = Depends(get_current_user)
):
    """Get patients filtered by hospital and optional status"""
    query = {}
    
    # Hospital-based filtering (MANDATORY for non-admin)
    if user["role"] == "Admin":
        if hospital_id:
            query["hospital_id"] = hospital_id
    else:
        # Non-admin can only see patients from their assigned hospitals
        user_hospitals = user.get("hospital_ids", [])
        if hospital_id:
            if hospital_id not in user_hospitals:
                raise HTTPException(status_code=403, detail="You don't have access to this hospital")
            query["hospital_id"] = hospital_id
        else:
            query["hospital_id"] = {"$in": user_hospitals}
    
    if status:
        query["status"] = status
    if eligibility_status:
        query["eligibility_status"] = eligibility_status
    
    patients = await db.patients.find(query).sort("created_at", -1).to_list(1000)
    return [serialize_doc(p) for p in patients]

@api_router.get("/patients/{patient_id}")
async def get_patient(patient_id: str, user = Depends(get_current_user)):
    """Get patient by ID"""
    patient = await db.patients.find_one({"_id": ObjectId(patient_id)})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    
    # Verify hospital access
    if user["role"] != "Admin":
        if patient["hospital_id"] not in user.get("hospital_ids", []):
            raise HTTPException(status_code=403, detail="You don't have access to this patient")
    
    return serialize_doc(patient)

@api_router.put("/patients/{patient_id}")
async def update_patient(patient_id: str, patient_data: PatientUpdate, user = Depends(get_current_user)):
    """Update patient"""
    patient = await db.patients.find_one({"_id": ObjectId(patient_id)})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    
    # Verify hospital access
    if user["role"] != "Admin":
        if patient["hospital_id"] not in user.get("hospital_ids", []):
            raise HTTPException(status_code=403, detail="You don't have access to this patient")
    
    update_dict = {k: v for k, v in patient_data.dict().items() if v is not None}
    update_dict["updated_at"] = datetime.now(timezone.utc)
    
    await db.patients.update_one(
        {"_id": ObjectId(patient_id)},
        {"$set": update_dict}
    )
    
    await create_audit_log(user["id"], patient["hospital_id"], "Patient Updated", patient_id)
    
    updated_patient = await db.patients.find_one({"_id": ObjectId(patient_id)})
    return serialize_doc(updated_patient)

@api_router.delete("/patients/{patient_id}")
async def delete_patient(patient_id: str, user = Depends(get_current_user)):
    """Delete patient (Admin only)"""
    if user["role"] != "Admin":
        raise HTTPException(status_code=403, detail="Only Admin can delete patients")
    
    patient = await db.patients.find_one({"_id": ObjectId(patient_id)})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    
    await db.patients.delete_one({"_id": ObjectId(patient_id)})
    await create_audit_log(user["id"], patient["hospital_id"], "Patient Deleted", patient_id)
    
    return {"message": "Patient deleted successfully"}

# ============= ASSESSMENT ENDPOINTS =============

@api_router.post("/assessments")
async def create_assessment(assessment_data: AssessmentCreate, user = Depends(get_current_user)):
    """Create a new assessment"""
    # Get patient to verify access
    patient = await db.patients.find_one({"_id": ObjectId(assessment_data.patient_id)})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    
    if user["role"] != "Admin":
        if patient["hospital_id"] not in user.get("hospital_ids", []):
            raise HTTPException(status_code=403, detail="You don't have access to this patient")
    
    assessment_dict = {
        "patient_id": assessment_data.patient_id,
        "created_by": user["id"],
        "created_by_name": user["full_name"],
        "discipline": assessment_data.discipline,
        "notes": assessment_data.notes,
        "score": assessment_data.score,
        "measurements": assessment_data.measurements or {},
        "created_at": datetime.now(timezone.utc)
    }
    
    result = await db.assessments.insert_one(assessment_dict)
    assessment_dict["id"] = str(result.inserted_id)
    
    await create_audit_log(user["id"], patient["hospital_id"], "Assessment Created", assessment_data.patient_id)
    
    return serialize_doc(assessment_dict)

@api_router.get("/assessments")
async def get_assessments(
    patient_id: Optional[str] = None,
    discipline: Optional[str] = None,
    user = Depends(get_current_user)
):
    """Get assessments"""
    query = {}
    if patient_id:
        query["patient_id"] = patient_id
    if discipline:
        query["discipline"] = discipline
    
    assessments = await db.assessments.find(query).sort("created_at", -1).to_list(500)
    return [serialize_doc(a) for a in assessments]

@api_router.get("/assessments/patient/{patient_id}")
async def get_patient_assessments(patient_id: str, user = Depends(get_current_user)):
    """Get all assessments for a patient"""
    patient = await db.patients.find_one({"_id": ObjectId(patient_id)})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    
    if user["role"] != "Admin":
        if patient["hospital_id"] not in user.get("hospital_ids", []):
            raise HTTPException(status_code=403, detail="You don't have access to this patient")
    
    assessments = await db.assessments.find({"patient_id": patient_id}).sort("created_at", -1).to_list(100)
    return [serialize_doc(a) for a in assessments]

# ============= TEAM NOTES ENDPOINTS =============

@api_router.post("/team-notes")
async def create_team_note(note_data: TeamNoteCreate, user = Depends(get_current_user)):
    """Create a team note"""
    patient = await db.patients.find_one({"_id": ObjectId(note_data.patient_id)})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    
    if user["role"] != "Admin":
        if patient["hospital_id"] not in user.get("hospital_ids", []):
            raise HTTPException(status_code=403, detail="You don't have access to this patient")
    
    discipline = get_discipline_from_role(user["role"])
    
    note_dict = {
        "patient_id": note_data.patient_id,
        "author_id": user["id"],
        "author_name": user["full_name"],
        "discipline": discipline,
        "note_text": note_data.note_text,
        "timestamp": datetime.now(timezone.utc)
    }
    
    result = await db.team_notes.insert_one(note_dict)
    note_dict["id"] = str(result.inserted_id)
    
    await create_audit_log(user["id"], patient["hospital_id"], "Note Added", note_data.patient_id)
    
    return serialize_doc(note_dict)

@api_router.get("/team-notes/patient/{patient_id}")
async def get_patient_notes(patient_id: str, user = Depends(get_current_user)):
    """Get all notes for a patient grouped by discipline"""
    patient = await db.patients.find_one({"_id": ObjectId(patient_id)})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    
    if user["role"] != "Admin":
        if patient["hospital_id"] not in user.get("hospital_ids", []):
            raise HTTPException(status_code=403, detail="You don't have access to this patient")
    
    notes = await db.team_notes.find({"patient_id": patient_id}).sort("timestamp", -1).to_list(500)
    
    # Group by discipline
    grouped_notes = {}
    for note in notes:
        discipline = note.get("discipline", "Other")
        if discipline not in grouped_notes:
            grouped_notes[discipline] = []
        grouped_notes[discipline].append(serialize_doc(note))
    
    return {
        "all_notes": [serialize_doc(n) for n in notes],
        "grouped_by_discipline": grouped_notes
    }

# ============= MDT MEETING ENDPOINTS =============

@api_router.post("/mdt-meetings")
async def create_mdt_meeting(meeting_data: MDTMeetingCreate, user = Depends(get_current_user)):
    """Create an MDT meeting (Consultant/Admin only)"""
    if user["role"] not in ["Consultant", "Admin"]:
        raise HTTPException(status_code=403, detail="Only Consultant or Admin can create MDT meetings")
    
    # Verify patient exists
    patient = await db.patients.find_one({"_id": ObjectId(meeting_data.patient_id)})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    
    meeting_dict = {
        "patient_id": meeting_data.patient_id,
        "patient_name": patient.get("full_name", "Unknown"),
        "hospital_id": meeting_data.hospital_id,
        "meeting_date": meeting_data.meeting_date,
        "status": "Scheduled",
        "final_decision": None,
        "created_by": user["id"],
        "created_by_name": user["full_name"],
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
        "locked": False
    }
    
    result = await db.mdt_meetings.insert_one(meeting_dict)
    meeting_id = str(result.inserted_id)
    meeting_dict["id"] = meeting_id
    
    # Create attendee records
    for attendee_id in meeting_data.attendee_ids:
        attendee_user = await db.users.find_one({"_id": ObjectId(attendee_id)})
        if attendee_user:
            attendee_record = {
                "meeting_id": meeting_id,
                "user_id": attendee_id,
                "user_name": attendee_user["full_name"],
                "role": attendee_user["role"],
                "comment": None,
                "created_at": datetime.now(timezone.utc)
            }
            await db.mdt_attendees.insert_one(attendee_record)
    
    await create_audit_log(user["id"], meeting_data.hospital_id, "MDT Meeting Created", meeting_data.patient_id)
    
    return serialize_doc(meeting_dict)

@api_router.get("/mdt-meetings")
async def get_mdt_meetings(
    hospital_id: Optional[str] = None,
    status: Optional[str] = None,
    user = Depends(get_current_user)
):
    """Get MDT meetings"""
    query = {}
    
    if user["role"] == "Admin":
        if hospital_id:
            query["hospital_id"] = hospital_id
    else:
        user_hospitals = user.get("hospital_ids", [])
        if hospital_id:
            if hospital_id not in user_hospitals:
                raise HTTPException(status_code=403, detail="You don't have access to this hospital")
            query["hospital_id"] = hospital_id
        else:
            query["hospital_id"] = {"$in": user_hospitals}
    
    if status:
        query["status"] = status
    
    meetings = await db.mdt_meetings.find(query).sort("meeting_date", -1).to_list(500)
    
    # Add attendees to each meeting
    result = []
    for meeting in meetings:
        meeting_data = serialize_doc(meeting)
        attendees = await db.mdt_attendees.find({"meeting_id": meeting_data["id"]}).to_list(50)
        meeting_data["attendees"] = [serialize_doc(a) for a in attendees]
        result.append(meeting_data)
    
    return result

@api_router.get("/mdt-meetings/{meeting_id}")
async def get_mdt_meeting(meeting_id: str, user = Depends(get_current_user)):
    """Get MDT meeting by ID"""
    meeting = await db.mdt_meetings.find_one({"_id": ObjectId(meeting_id)})
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    
    meeting_data = serialize_doc(meeting)
    
    # Get attendees
    attendees = await db.mdt_attendees.find({"meeting_id": meeting_id}).to_list(50)
    meeting_data["attendees"] = [serialize_doc(a) for a in attendees]
    
    return meeting_data

@api_router.post("/mdt-meetings/{meeting_id}/comment")
async def add_mdt_comment(meeting_id: str, comment_data: MDTCommentCreate, user = Depends(get_current_user)):
    """Add a comment to MDT meeting"""
    meeting = await db.mdt_meetings.find_one({"_id": ObjectId(meeting_id)})
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    
    if meeting.get("locked"):
        raise HTTPException(status_code=400, detail="Meeting is locked and cannot be modified")
    
    # Update or create attendee comment
    await db.mdt_attendees.update_one(
        {"meeting_id": meeting_id, "user_id": user["id"]},
        {
            "$set": {
                "comment": comment_data.comment,
                "updated_at": datetime.now(timezone.utc)
            },
            "$setOnInsert": {
                "meeting_id": meeting_id,
                "user_id": user["id"],
                "user_name": user["full_name"],
                "role": user["role"],
                "created_at": datetime.now(timezone.utc)
            }
        },
        upsert=True
    )
    
    return {"message": "Comment added successfully"}

@api_router.post("/mdt-meetings/{meeting_id}/decision")
async def set_mdt_decision(meeting_id: str, decision_data: MDTDecisionUpdate, user = Depends(get_current_user)):
    """Set final MDT decision (Consultant only)"""
    if user["role"] not in ["Consultant", "Admin"]:
        raise HTTPException(status_code=403, detail="Only Consultant can set final MDT decision")
    
    meeting = await db.mdt_meetings.find_one({"_id": ObjectId(meeting_id)})
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    
    if meeting.get("locked"):
        raise HTTPException(status_code=400, detail="Meeting is already completed and locked")
    
    valid_decisions = ["Eligible", "Not Eligible", "Deferred"]
    if decision_data.final_decision not in valid_decisions:
        raise HTTPException(status_code=400, detail=f"Invalid decision. Must be one of: {', '.join(valid_decisions)}")
    
    # Update meeting
    await db.mdt_meetings.update_one(
        {"_id": ObjectId(meeting_id)},
        {"$set": {
            "final_decision": decision_data.final_decision,
            "status": "Completed",
            "locked": True,
            "decision_by": user["id"],
            "decision_by_name": user["full_name"],
            "decision_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc)
        }}
    )
    
    # Update patient eligibility status
    eligibility_map = {
        "Eligible": "Approved",
        "Not Eligible": "Rejected",
        "Deferred": "Pending MDT"
    }
    
    await db.patients.update_one(
        {"_id": ObjectId(meeting["patient_id"])},
        {"$set": {
            "eligibility_status": eligibility_map.get(decision_data.final_decision, "Pending MDT"),
            "updated_at": datetime.now(timezone.utc)
        }}
    )
    
    await create_audit_log(
        user["id"], 
        meeting["hospital_id"], 
        "MDT Decision Made", 
        meeting["patient_id"],
        {"decision": decision_data.final_decision}
    )
    
    return {"message": f"Decision '{decision_data.final_decision}' recorded successfully"}

# ============= AUDIT LOG ENDPOINTS =============

@api_router.get("/audit-logs")
async def get_audit_logs(
    hospital_id: Optional[str] = None,
    action_type: Optional[str] = None,
    patient_id: Optional[str] = None,
    limit: int = 100,
    user = Depends(get_current_user)
):
    """Get audit logs (Admin only for all, others see their hospital)"""
    query = {}
    
    if user["role"] != "Admin":
        query["hospital_id"] = {"$in": user.get("hospital_ids", [])}
    elif hospital_id:
        query["hospital_id"] = hospital_id
    
    if action_type:
        query["action_type"] = action_type
    if patient_id:
        query["patient_id"] = patient_id
    
    logs = await db.audit_logs.find(query).sort("timestamp", -1).limit(limit).to_list(limit)
    
    # Enrich with user names
    result = []
    for log in logs:
        log_data = serialize_doc(log)
        if log_data.get("user_id"):
            user_doc = await db.users.find_one({"_id": ObjectId(log_data["user_id"])})
            if user_doc:
                log_data["user_name"] = user_doc.get("full_name", "Unknown")
        result.append(log_data)
    
    return result

# ============= OUTCOMES ENDPOINTS =============

class OutcomeCreate(BaseModel):
    patient_id: Optional[str] = None
    patient_name: Optional[str] = None
    time_point: Optional[str] = None  # 'pre' or 'post'
    measurements: Optional[Dict[str, Any]] = None
    outcomes: Optional[Dict[str, Any]] = None  # Frontend format
    composite_score: Optional[Dict[str, Any]] = None  # Frontend calculated score
    notes: Optional[str] = None

@api_router.post("/outcomes")
async def create_outcome(outcome_data: OutcomeCreate, user = Depends(get_current_user)):
    """Create a new outcome measurement"""
    
    # Handle both formats: patient_id or patient_name
    patient = None
    patient_id = outcome_data.patient_id
    
    if patient_id:
        patient = await db.patients.find_one({"_id": ObjectId(patient_id)})
        if not patient:
            raise HTTPException(status_code=404, detail="Patient not found")
    
    # Build outcome dict based on format received
    if outcome_data.composite_score:
        # Frontend format with pre-calculated scores
        outcome_dict = {
            "patient_id": patient_id,
            "patient_name": outcome_data.patient_name or (patient.get("full_name") if patient else "Unknown"),
            "outcomes": outcome_data.outcomes or {},
            "total_score": outcome_data.composite_score.get("totalScore", 0),
            "max_possible": outcome_data.composite_score.get("maxPossible", 100),
            "percentage": outcome_data.composite_score.get("percentage", 0),
            "interpretation": outcome_data.composite_score.get("interpretation", ""),
            "domain_scores": outcome_data.composite_score.get("domainScores", {}),
            "notes": outcome_data.notes,
            "created_by": user["id"],
            "created_by_name": user["full_name"],
            "created_at": datetime.now(timezone.utc)
        }
    else:
        # Original format
        outcome_dict = {
            "patient_id": patient_id,
            "patient_name": patient.get("full_name") if patient else outcome_data.patient_name or "Unknown",
            "time_point": outcome_data.time_point,
            "measurements": outcome_data.measurements or {},
            "notes": outcome_data.notes,
            "created_by": user["id"],
            "created_by_name": user["full_name"],
            "created_at": datetime.now(timezone.utc)
        }
    
    result = await db.outcomes.insert_one(outcome_dict)
    outcome_dict["id"] = str(result.inserted_id)
    
    hospital_id = patient.get("hospital_id") if patient else user.get("hospital_ids", [""])[0]
    await create_audit_log(user["id"], hospital_id, "Outcome Created", patient_id or "manual_entry")
    
    return serialize_doc(outcome_dict)

@api_router.get("/outcomes")
async def get_outcomes(patient_id: Optional[str] = None, user = Depends(get_current_user)):
    """Get outcomes"""
    query = {}
    if patient_id:
        query["patient_id"] = patient_id
    
    outcomes = await db.outcomes.find(query).sort("created_at", -1).to_list(500)
    return [serialize_doc(o) for o in outcomes]

@api_router.get("/outcomes/patient/{patient_id}")
async def get_patient_outcomes(patient_id: str, user = Depends(get_current_user)):
    """Get all outcomes for a patient"""
    patient = await db.patients.find_one({"_id": ObjectId(patient_id)})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    
    if user["role"] != "Admin":
        if patient["hospital_id"] not in user.get("hospital_ids", []):
            raise HTTPException(status_code=403, detail="You don't have access to this patient")
    
    outcomes = await db.outcomes.find({"patient_id": patient_id}).sort("created_at", -1).to_list(100)
    
    # Group by time_point
    grouped = {"pre": [], "post": []}
    for outcome in outcomes:
        time_point = outcome.get("time_point", "pre")
        if time_point in grouped:
            grouped[time_point].append(serialize_doc(outcome))
    
    return {
        "all_outcomes": [serialize_doc(o) for o in outcomes],
        "grouped": grouped
    }

# ============= FOLLOW-UP ENDPOINTS =============

class FollowUpCreate(BaseModel):
    patient_id: str
    time_point: str  # 'completion', '3_months', '6_months', '12_months'
    status: str  # 'stable', 'improved', 'declined', 'exacerbation'
    measurements: Optional[Dict[str, Any]] = None
    notes: Optional[str] = None
    re_enrollment_recommended: bool = False

@api_router.post("/followups")
async def create_followup(followup_data: FollowUpCreate, user = Depends(get_current_user)):
    """Create a follow-up assessment"""
    patient = await db.patients.find_one({"_id": ObjectId(followup_data.patient_id)})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    
    followup_dict = {
        "patient_id": followup_data.patient_id,
        "time_point": followup_data.time_point,
        "status": followup_data.status,
        "measurements": followup_data.measurements or {},
        "notes": followup_data.notes,
        "re_enrollment_recommended": followup_data.re_enrollment_recommended,
        "created_by": user["id"],
        "created_by_name": user["full_name"],
        "created_at": datetime.now(timezone.utc)
    }
    
    result = await db.followups.insert_one(followup_dict)
    followup_dict["id"] = str(result.inserted_id)
    
    # Update patient status if re-enrollment recommended
    if followup_data.re_enrollment_recommended:
        await db.patients.update_one(
            {"_id": ObjectId(followup_data.patient_id)},
            {"$set": {"status": "Follow-up", "updated_at": datetime.now(timezone.utc)}}
        )
    
    await create_audit_log(user["id"], patient["hospital_id"], "Follow-up Created", followup_data.patient_id)
    
    return serialize_doc(followup_dict)

@api_router.get("/followups/patient/{patient_id}")
async def get_patient_followups(patient_id: str, user = Depends(get_current_user)):
    """Get all follow-ups for a patient"""
    patient = await db.patients.find_one({"_id": ObjectId(patient_id)})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    
    followups = await db.followups.find({"patient_id": patient_id}).sort("created_at", -1).to_list(100)
    return [serialize_doc(f) for f in followups]

@api_router.get("/followups")
async def get_all_followups(hospital_id: Optional[str] = None, user = Depends(get_current_user)):
    """Get all follow-ups, optionally filtered by hospital"""
    # Get patient IDs for the hospital filter
    patient_query = {}
    if user["role"] == "Admin":
        if hospital_id:
            patient_query["hospital_id"] = hospital_id
    else:
        user_hospitals = user.get("hospital_ids", [])
        if hospital_id and hospital_id in user_hospitals:
            patient_query["hospital_id"] = hospital_id
        else:
            patient_query["hospital_id"] = {"$in": user_hospitals}
    
    # Get patients for this hospital
    patients = await db.patients.find(patient_query, {"_id": 1}).to_list(1000)
    patient_ids = [str(p["_id"]) for p in patients]
    
    # Get follow-ups for these patients
    followups = await db.followups.find({"patient_id": {"$in": patient_ids}}).sort("created_at", -1).to_list(100)
    return [serialize_doc(f) for f in followups]

# Follow-up score calculation model
class FollowUpScoreRequest(BaseModel):
    baseline_measures: Dict[str, Any]
    current_measures: Dict[str, Any]

@api_router.post("/followups/calculate-score")
async def calculate_followup_score(request: FollowUpScoreRequest):
    """Calculate follow-up composite score based on baseline and current measures"""
    baseline = request.baseline_measures
    current = request.current_measures
    
    # Initialize scoring components
    functional_score = 0
    functional_max = 30
    symptoms_score = 0
    symptoms_max = 25
    clinical_score = 0
    clinical_max = 20
    adherence_score = 0
    adherence_max = 15
    oxygen_score = 0
    oxygen_max = 10
    
    # Track changes
    recommendations = []
    re_enrollment_triggers = []
    
    # 1. Functional Capacity (30% weight)
    # 6MWT improvement
    if baseline.get('six_mwt') and current.get('six_mwt'):
        baseline_6mwt = float(baseline.get('six_mwt', 0))
        current_6mwt = float(current.get('six_mwt', 0))
        if baseline_6mwt > 0:
            change = ((current_6mwt - baseline_6mwt) / baseline_6mwt) * 100
            if change >= 10:  # >10% improvement
                functional_score += 15
            elif change >= 0:  # maintained
                functional_score += 10
            elif change >= -10:  # mild decline
                functional_score += 5
            else:  # significant decline
                re_enrollment_triggers.append("6MWT decline >10%")
    
    # Sit-to-stand improvement  
    if baseline.get('one_min_sts') and current.get('one_min_sts'):
        baseline_sts = int(baseline.get('one_min_sts', 0))
        current_sts = int(current.get('one_min_sts', 0))
        if baseline_sts > 0:
            change = ((current_sts - baseline_sts) / baseline_sts) * 100
            if change >= 10:
                functional_score += 15
            elif change >= 0:
                functional_score += 10
            elif change >= -10:
                functional_score += 5
            else:
                re_enrollment_triggers.append("Sit-to-stand decline >10%")
    
    # Determine functional status
    if functional_score >= 25:
        functional_status = "maintained"
    elif functional_score >= 15:
        functional_status = "partial_decline"
    else:
        functional_status = "significant_decline"
    
    # 2. Symptoms & Quality of Life (25% weight)
    # mMRC improvement (lower is better)
    if baseline.get('mmrc') is not None and current.get('mmrc') is not None:
        baseline_mmrc = int(baseline.get('mmrc', 0))
        current_mmrc = int(current.get('mmrc', 0))
        change = baseline_mmrc - current_mmrc  # positive = improvement
        if change >= 1:
            symptoms_score += 13
        elif change == 0:
            symptoms_score += 8
        elif change == -1:
            symptoms_score += 4
        else:
            re_enrollment_triggers.append("mMRC worsened by ≥2 points")
    
    # CAT score improvement (lower is better)
    if baseline.get('cat') is not None and current.get('cat') is not None:
        baseline_cat = int(baseline.get('cat', 0))
        current_cat = int(current.get('cat', 0))
        change = baseline_cat - current_cat  # positive = improvement
        if change >= 4:  # MCID is 2-4 points
            symptoms_score += 12
        elif change >= 0:
            symptoms_score += 8
        elif change >= -4:
            symptoms_score += 4
        else:
            re_enrollment_triggers.append("CAT score worsened by ≥4 points")
    
    # Determine symptoms status
    if symptoms_score >= 20:
        symptoms_status = "maintained"
    elif symptoms_score >= 12:
        symptoms_status = "partial_decline"
    else:
        symptoms_status = "significant_decline"
    
    # 3. Clinical Events (20% weight)
    exacerbations = int(current.get('exacerbations', 0))
    hospital_admissions = int(current.get('hospital_admissions', 0))
    er_visits = int(current.get('er_visits', 0))
    
    # Score based on clinical events
    if exacerbations == 0 and hospital_admissions == 0 and er_visits == 0:
        clinical_score = 20
        clinical_status = "maintained"
    elif exacerbations <= 1 and hospital_admissions == 0:
        clinical_score = 15
        clinical_status = "maintained"
    elif exacerbations <= 2 or hospital_admissions == 1:
        clinical_score = 10
        clinical_status = "partial_decline"
    else:
        clinical_score = 5
        clinical_status = "significant_decline"
        re_enrollment_triggers.append(f"Multiple exacerbations ({exacerbations}) or hospitalizations ({hospital_admissions})")
    
    # 4. Exercise Adherence (15% weight)
    adherence_rate = int(current.get('exercise_adherence', 0))
    if adherence_rate >= 80:
        adherence_score = 15
        adherence_status = "maintained"
    elif adherence_rate >= 60:
        adherence_score = 10
        adherence_status = "maintained"
    elif adherence_rate >= 40:
        adherence_score = 6
        adherence_status = "partial_decline"
        recommendations.append("Consider reinforcement session for exercise technique")
    else:
        adherence_score = 3
        adherence_status = "significant_decline"
        recommendations.append("Urgent exercise program reassessment needed")
    
    # 5. Oxygen Requirement (10% weight)
    oxygen_map = {'none': 0, 'exertion': 1, 'rest': 2, 'continuous': 3}
    baseline_o2 = oxygen_map.get(baseline.get('oxygen_requirement', 'none'), 0)
    current_o2 = oxygen_map.get(current.get('oxygen_requirement', 'none'), 0)
    
    o2_change = baseline_o2 - current_o2  # positive = improvement
    if o2_change > 0:
        oxygen_score = 10
        oxygen_status = "maintained"
        recommendations.append("Oxygen requirement improved - consider titration")
    elif o2_change == 0:
        oxygen_score = 8
        oxygen_status = "maintained"
    elif o2_change == -1:
        oxygen_score = 5
        oxygen_status = "partial_decline"
    else:
        oxygen_score = 2
        oxygen_status = "significant_decline"
        re_enrollment_triggers.append("Oxygen requirement significantly increased")
    
    # Calculate composite score
    composite_score = functional_score + symptoms_score + clinical_score + adherence_score + oxygen_score
    
    # Determine action pathway
    if composite_score >= 80:
        action_pathway = "continue_home"
        recommendations.insert(0, "Continue home exercise program with regular monitoring")
    elif composite_score >= 60:
        action_pathway = "reinforcement_session"
        recommendations.insert(0, "Schedule reinforcement/booster session")
    else:
        action_pathway = "re_enrollment"
        recommendations.insert(0, "Consider full program re-enrollment and MDT review")
    
    return {
        "composite_score": composite_score,
        "action_pathway": action_pathway,
        "functional_capacity": {
            "score": functional_score,
            "max_score": functional_max,
            "status": functional_status,
            "change_from_baseline": None
        },
        "symptoms_qol": {
            "score": symptoms_score,
            "max_score": symptoms_max,
            "status": symptoms_status,
            "change_from_baseline": None
        },
        "clinical_events": {
            "score": clinical_score,
            "max_score": clinical_max,
            "status": clinical_status,
            "change_from_baseline": None
        },
        "exercise_adherence": {
            "score": adherence_score,
            "max_score": adherence_max,
            "status": adherence_status,
            "change_from_baseline": None
        },
        "oxygen_requirement": {
            "score": oxygen_score,
            "max_score": oxygen_max,
            "status": oxygen_status,
            "change_from_baseline": None
        },
        "weighted_breakdown": {
            "functional_capacity": functional_score,
            "symptoms_qol": symptoms_score,
            "clinical_events": clinical_score,
            "exercise_adherence": adherence_score,
            "oxygen_requirement": oxygen_score
        },
        "recommendations": recommendations,
        "re_enrollment_triggers": re_enrollment_triggers
    }

# ============= DASHBOARD / STATS ENDPOINTS =============

@api_router.get("/dashboard/stats")
async def get_dashboard_stats(hospital_id: Optional[str] = None, user = Depends(get_current_user)):
    """Get dashboard statistics"""
    query = {}
    
    # Hospital filtering
    if user["role"] == "Admin":
        if hospital_id:
            query["hospital_id"] = hospital_id
    else:
        user_hospitals = user.get("hospital_ids", [])
        if hospital_id and hospital_id in user_hospitals:
            query["hospital_id"] = hospital_id
        else:
            query["hospital_id"] = {"$in": user_hospitals}
    
    # Patient stats - ALL patients
    total_patients = await db.patients.count_documents(query)
    
    # Patients with completed assessments (have assessment_result with priority_score)
    assessed_query = {**query, "assessment_result.priority_score": {"$exists": True, "$ne": None}}
    assessed_patients = await db.patients.count_documents(assessed_query)
    
    active_query = {**query, "status": "Active"}
    active_patients = await db.patients.count_documents(active_query)
    
    followup_query = {**query, "status": "Follow-up"}
    followup_patients = await db.patients.count_documents(followup_query)
    
    completed_query = {**query, "status": "Completed"}
    completed_patients = await db.patients.count_documents(completed_query)
    
    pending_mdt_query = {**query, "eligibility_status": "Pending MDT"}
    pending_mdt = await db.patients.count_documents(pending_mdt_query)
    
    approved_query = {**query, "eligibility_status": "Approved"}
    approved = await db.patients.count_documents(approved_query)
    
    rejected_query = {**query, "eligibility_status": "Rejected"}
    rejected = await db.patients.count_documents(rejected_query)
    
    # Eligibility stats (from patients with completed assessment_result)
    eligible_query = {**query, "assessment_result.eligible": True, "assessment_result.priority_score": {"$exists": True}}
    eligible_patients = await db.patients.count_documents(eligible_query)
    
    not_eligible_query = {**query, "assessment_result.eligible": False, "assessment_result.priority_score": {"$exists": True}}
    not_eligible_patients = await db.patients.count_documents(not_eligible_query)
    
    # Priority distribution (only from patients with assessment results)
    critical_query = {**query, "assessment_result.priority_level": "Critical"}
    critical_count = await db.patients.count_documents(critical_query)
    
    high_query = {**query, "assessment_result.priority_level": "High"}
    high_count = await db.patients.count_documents(high_query)
    
    medium_query = {**query, "assessment_result.priority_level": "Medium"}
    medium_count = await db.patients.count_documents(medium_query)
    
    low_query = {**query, "assessment_result.priority_level": "Low"}
    low_count = await db.patients.count_documents(low_query)
    
    # MDT stats
    mdt_query = {}
    if hospital_id or (user["role"] != "Admin"):
        mdt_query["hospital_id"] = hospital_id if hospital_id else {"$in": user.get("hospital_ids", [])}
    
    scheduled_mdt = await db.mdt_meetings.count_documents({**mdt_query, "status": "Scheduled"})
    completed_mdt = await db.mdt_meetings.count_documents({**mdt_query, "status": "Completed"})
    
    # ============= OUTCOME STATISTICS =============
    # Get all patient IDs for this query
    patient_ids = []
    patients_cursor = db.patients.find(query, {"_id": 1})
    async for p in patients_cursor:
        patient_ids.append(str(p["_id"]))
    
    # Get outcomes for these patients
    outcome_stats = {
        "total_outcomes": 0,
        "average_score": 0,
        "response_distribution": {
            "excellent": 0,
            "good": 0,
            "moderate": 0,
            "mild": 0,
            "poor": 0
        },
        "domain_averages": {
            "functional": {"average": 0, "count": 0},
            "dyspnea": {"average": 0, "count": 0},
            "quality_of_life": {"average": 0, "count": 0},
            "psychological": {"average": 0, "count": 0},
            "muscle_strength": {"average": 0, "count": 0},
            "clinical": {"average": 0, "count": 0},
            "oxygenation": {"average": 0, "count": 0}
        },
        "measure_improvements": {
            "6mwt": {"improvement_rate": 0, "avg_change": 0, "count": 0},
            "mmrc": {"improvement_rate": 0, "avg_change": 0, "count": 0},
            "cat": {"improvement_rate": 0, "avg_change": 0, "count": 0},
            "sgrq": {"improvement_rate": 0, "avg_change": 0, "count": 0}
        },
        "individual_outcomes": []
    }
    
    if patient_ids:
        # Get outcomes that either:
        # 1. Have a patient_id matching a patient in this hospital
        # 2. Have no patient_id (manual entries) - include all of these
        outcomes_query = {
            "$or": [
                {"patient_id": {"$in": patient_ids}},
                {"patient_id": None},
                {"patient_id": {"$exists": False}}
            ]
        }
        outcomes = await db.outcomes.find(outcomes_query).to_list(500)
    else:
        # If no patient filter, get all outcomes including manual entries
        outcomes = await db.outcomes.find({}).to_list(500)
    
    if outcomes:
        total_scores = []
        domain_totals = {k: [] for k in outcome_stats["domain_averages"].keys()}
        measure_data = {k: {"improvements": 0, "total": 0, "changes": []} for k in outcome_stats["measure_improvements"].keys()}
        
        for outcome in outcomes:
            # Get patient name - either from linked patient or from outcome record
            patient_name = outcome.get("patient_name", "Unknown")
            if outcome.get("patient_id"):
                try:
                    patient = await db.patients.find_one({"_id": ObjectId(outcome["patient_id"])})
                    if patient:
                        patient_name = patient.get("full_name", patient_name)
                except:
                    pass
            
            # Calculate percentage score
            total_score = outcome.get("total_score", 0)
            max_possible = outcome.get("max_possible", 100)
            percentage = round((total_score / max_possible * 100) if max_possible > 0 else 0, 1)
            total_scores.append(percentage)
            
            # Response distribution
            if percentage >= 80:
                outcome_stats["response_distribution"]["excellent"] += 1
            elif percentage >= 60:
                outcome_stats["response_distribution"]["good"] += 1
            elif percentage >= 40:
                outcome_stats["response_distribution"]["moderate"] += 1
            elif percentage >= 20:
                outcome_stats["response_distribution"]["mild"] += 1
            else:
                outcome_stats["response_distribution"]["poor"] += 1
            
            # Domain scores
            domain_scores = outcome.get("domain_scores", {})
            for domain, data in domain_scores.items():
                if domain in domain_totals:
                    domain_pct = data.get("percentage", 0)
                    domain_totals[domain].append(domain_pct)
            
            # Measure changes
            measure_changes = outcome.get("measure_changes", {})
            for measure, data in measure_changes.items():
                measure_key = measure.lower().replace("-", "").replace("_", "")
                if measure_key in measure_data or measure in measure_data:
                    key = measure_key if measure_key in measure_data else measure
                    pct_change = data.get("pct_change", 0)
                    measure_data[key]["changes"].append(pct_change)
                    measure_data[key]["total"] += 1
                    if pct_change > 0:
                        measure_data[key]["improvements"] += 1
            
            # Individual outcome
            outcome_stats["individual_outcomes"].append({
                "id": str(outcome.get("_id", "")),
                    "patient_id": outcome.get("patient_id"),
                    "patient_name": patient_name,
                    "total_score": total_score,
                    "max_possible": max_possible,
                    "percentage": percentage,
                    "interpretation": outcome.get("interpretation", ""),
                    "domain_scores": domain_scores,
                    "measure_changes": measure_changes,
                    "created_at": outcome.get("created_at", "").isoformat() if outcome.get("created_at") else None
                })
            
            # Calculate averages
            outcome_stats["total_outcomes"] = len(outcomes)
            outcome_stats["average_score"] = round(sum(total_scores) / len(total_scores), 1) if total_scores else 0
            
            # Domain averages
            for domain, values in domain_totals.items():
                if values:
                    outcome_stats["domain_averages"][domain] = {
                        "average": round(sum(values) / len(values), 1),
                        "count": len(values)
                    }
            
            # Measure improvements
            for measure, data in measure_data.items():
                if data["total"] > 0:
                    outcome_stats["measure_improvements"][measure] = {
                        "improvement_rate": round((data["improvements"] / data["total"]) * 100, 1),
                        "avg_change": round(sum(data["changes"]) / len(data["changes"]), 1) if data["changes"] else 0,
                        "count": data["total"]
                    }
    
    return {
        "total_patients": total_patients,
        "assessed_patients": assessed_patients,  # Patients with completed assessments
        "active_patients": active_patients,
        "followup_patients": followup_patients,
        "completed_programs": completed_patients,
        "pending_mdt_cases": pending_mdt,
        "approved_patients": approved,
        "rejected_patients": rejected,
        "eligible_patients": eligible_patients,
        "not_eligible": not_eligible_patients,
        "scheduled_mdt_meetings": scheduled_mdt,
        "completed_mdt_meetings": completed_mdt,
        "priority_distribution": {
            "critical": critical_count,
            "high": high_count,
            "medium": medium_count,
            "low": low_count
        },
        "outcome_stats": outcome_stats
    }

# ============= LEGACY COMPATIBILITY ENDPOINTS =============

@api_router.get("/stats")
async def get_statistics(user = Depends(get_current_user)):
    """Legacy stats endpoint for backward compatibility"""
    return await get_dashboard_stats(user=user)

# ============= ROOT ENDPOINT =============

@api_router.get("/")
async def root():
    return {
        "message": "Pulmonary Rehabilitation MDT System API",
        "version": "3.0",
        "features": [
            "Role-based access control",
            "Hospital-based data isolation",
            "MDT Meeting workflow",
            "Team notes system",
            "Full audit logging"
        ]
    }

# ============= CORS MIDDLEWARE =============

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*", "https://expo12.netlify.app"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include the router
app.include_router(api_router)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
