from fastapi import FastAPI, APIRouter, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
from bson import ObjectId

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Helper function to convert ObjectId to string
def serialize_doc(doc):
    if doc and '_id' in doc:
        doc['_id'] = str(doc['_id'])
    return doc

# ============= MODELS =============

class PatientDemographics(BaseModel):
    first_name: str
    last_name: str
    age: int
    gender: str
    height_cm: float
    weight_kg: float
    bmi: Optional[float] = None
    smoking_status: str  # Never, Former, Current
    pack_years: Optional[float] = None

class RespiratoryCondition(BaseModel):
    copd: bool = False
    asthma: bool = False
    post_covid: bool = False
    pulmonary_fibrosis: bool = False
    bronchiectasis: bool = False
    other: Optional[str] = None

class PulmonaryFunctionTests(BaseModel):
    fev1_liters: Optional[float] = None
    fev1_percent_predicted: Optional[float] = None
    fvc_liters: Optional[float] = None
    fvc_percent_predicted: Optional[float] = None
    fev1_fvc_ratio: Optional[float] = None
    dlco_percent_predicted: Optional[float] = None

class FunctionalAssessment(BaseModel):
    six_minute_walk_distance_meters: Optional[float] = None
    mmrc_dyspnea_scale: Optional[int] = None  # 0-4
    cat_score: Optional[int] = None  # 0-40
    borg_scale: Optional[int] = None  # 0-10

class Comorbidities(BaseModel):
    cardiac_disease: bool = False
    cardiac_stable: Optional[bool] = None
    diabetes: bool = False
    hypertension: bool = False
    osteoporosis: bool = False
    depression_anxiety: bool = False
    musculoskeletal_limitations: bool = False
    cognitive_impairment: bool = False
    oxygen_therapy: bool = False

class ExclusionCriteria(BaseModel):
    unstable_cardiac_condition: bool = False
    recent_mi_3months: bool = False
    uncontrolled_arrhythmia: bool = False
    severe_aortic_stenosis: bool = False
    acute_pulmonary_embolism: bool = False
    active_cancer_treatment: bool = False
    severe_cognitive_impairment: bool = False
    unable_to_exercise: bool = False

class PatientCreate(BaseModel):
    demographics: PatientDemographics
    respiratory_conditions: RespiratoryCondition
    pulmonary_function_tests: PulmonaryFunctionTests
    functional_assessment: FunctionalAssessment
    comorbidities: Comorbidities
    exclusion_criteria: ExclusionCriteria
    medications: Optional[str] = None
    notes: Optional[str] = None

class AssessmentResult(BaseModel):
    eligible: bool
    risk_priority: str  # Low, Medium, High
    total_score: float
    eligibility_reasons: List[str]
    criteria_scores: Dict[str, Any]
    recommendations: List[str]

class Patient(BaseModel):
    id: Optional[str] = None
    demographics: PatientDemographics
    respiratory_conditions: RespiratoryCondition
    pulmonary_function_tests: PulmonaryFunctionTests
    functional_assessment: FunctionalAssessment
    comorbidities: Comorbidities
    exclusion_criteria: ExclusionCriteria
    medications: Optional[str] = None
    notes: Optional[str] = None
    assessment_result: Optional[AssessmentResult] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    assessed_by: Optional[str] = None

# ============= SCORING ALGORITHM =============

def calculate_bmi(height_cm: float, weight_kg: float) -> float:
    height_m = height_cm / 100
    return round(weight_kg / (height_m ** 2), 1)

def assess_patient(patient_data: PatientCreate, assessed_by: str = "Unknown") -> AssessmentResult:
    """Comprehensive assessment based on ATS/ERS guidelines"""
    
    reasons = []
    criteria_scores = {}
    recommendations = []
    total_score = 0
    
    # Calculate BMI
    bmi = calculate_bmi(patient_data.demographics.height_cm, patient_data.demographics.weight_kg)
    patient_data.demographics.bmi = bmi
    
    # Check Exclusion Criteria First (Auto-disqualify)
    exclusion_flags = []
    if patient_data.exclusion_criteria.unstable_cardiac_condition:
        exclusion_flags.append("Unstable cardiac condition")
    if patient_data.exclusion_criteria.recent_mi_3months:
        exclusion_flags.append("Recent MI within 3 months")
    if patient_data.exclusion_criteria.uncontrolled_arrhythmia:
        exclusion_flags.append("Uncontrolled arrhythmia")
    if patient_data.exclusion_criteria.severe_aortic_stenosis:
        exclusion_flags.append("Severe aortic stenosis")
    if patient_data.exclusion_criteria.acute_pulmonary_embolism:
        exclusion_flags.append("Acute pulmonary embolism")
    if patient_data.exclusion_criteria.severe_cognitive_impairment:
        exclusion_flags.append("Severe cognitive impairment")
    if patient_data.exclusion_criteria.unable_to_exercise:
        exclusion_flags.append("Unable to exercise")
    
    if exclusion_flags:
        return AssessmentResult(
            eligible=False,
            risk_priority="Not Eligible",
            total_score=0,
            eligibility_reasons=[f"EXCLUDED: {', '.join(exclusion_flags)}"],
            criteria_scores={"exclusion_criteria": exclusion_flags},
            recommendations=["Patient does not meet eligibility criteria due to exclusion factors. Address contraindications before reconsidering."]
        )
    
    # 1. Respiratory Condition Score (0-20 points)
    respiratory_score = 0
    if patient_data.respiratory_conditions.copd:
        respiratory_score += 20
        reasons.append("COPD diagnosis - primary indication")
    elif patient_data.respiratory_conditions.pulmonary_fibrosis:
        respiratory_score += 18
        reasons.append("Pulmonary fibrosis - strong indication")
    elif patient_data.respiratory_conditions.bronchiectasis:
        respiratory_score += 15
        reasons.append("Bronchiectasis - moderate indication")
    elif patient_data.respiratory_conditions.post_covid:
        respiratory_score += 15
        reasons.append("Post-COVID condition - moderate indication")
    elif patient_data.respiratory_conditions.asthma:
        # Note: Asthma scoring can be 6-12 based on severity, defaulting to 12
        respiratory_score += 12
        reasons.append("Severe or uncontrolled asthma - indication for rehabilitation")
    
    criteria_scores['respiratory_condition'] = respiratory_score
    total_score += respiratory_score
    
    # 2. Pulmonary Function Tests (0-25 points)
    pft_score = 0
    if patient_data.pulmonary_function_tests.fev1_percent_predicted:
        fev1 = patient_data.pulmonary_function_tests.fev1_percent_predicted
        if fev1 < 30:
            pft_score += 25
            reasons.append("Very severe airflow limitation (FEV1 <30%)")
        elif fev1 < 50:
            pft_score += 20
            reasons.append("Severe airflow limitation (FEV1 30-50%)")
        elif fev1 < 80:
            pft_score += 15
            reasons.append("Moderate airflow limitation (FEV1 50-80%)")
        else:
            pft_score += 8
            reasons.append("Mild airflow limitation (FEV1 >80%)")
    
    if patient_data.pulmonary_function_tests.dlco_percent_predicted:
        dlco = patient_data.pulmonary_function_tests.dlco_percent_predicted
        if dlco < 40:
            pft_score += 5
            reasons.append("Severely reduced DLCO (<40%)")
    
    criteria_scores['pulmonary_function'] = pft_score
    total_score += pft_score
    
    # 3. Functional Assessment (0-30 points)
    functional_score = 0
    
    if patient_data.functional_assessment.six_minute_walk_distance_meters:
        walk_dist = patient_data.functional_assessment.six_minute_walk_distance_meters
        if walk_dist < 300:
            functional_score += 18
            reasons.append("Severely reduced exercise capacity (6MWT <300m)")
        elif walk_dist < 400:
            functional_score += 12
            reasons.append("Moderately reduced exercise capacity (6MWT 300-400m)")
        elif walk_dist < 500:
            functional_score += 8
            reasons.append("Mildly reduced exercise capacity (6MWT 400-500m)")
    
    if patient_data.functional_assessment.mmrc_dyspnea_scale:
        mmrc = patient_data.functional_assessment.mmrc_dyspnea_scale
        if mmrc >= 3:
            functional_score += 10
            reasons.append("Severe dyspnea (mMRC ≥3)")
        elif mmrc >= 2:
            functional_score += 7
            reasons.append("Moderate dyspnea (mMRC 2)")
        elif mmrc >= 1:
            functional_score += 4
            reasons.append("Mild dyspnea (mMRC 1)")
    
    if patient_data.functional_assessment.cat_score:
        cat = patient_data.functional_assessment.cat_score
        if cat >= 30:
            functional_score += 5
            reasons.append("Very high impact on health status (CAT ≥30)")
        elif cat >= 20:
            functional_score += 4
            reasons.append("High impact on health status (CAT 20-29)")
        elif cat >= 10:
            functional_score += 2
            reasons.append("Medium impact on health status (CAT 10-19)")
    
    criteria_scores['functional_assessment'] = functional_score
    total_score += functional_score
    
    # 4. Comorbidities & Risk Factors (0-15 points)
    comorbidity_score = 0
    if patient_data.comorbidities.oxygen_therapy:
        comorbidity_score += 5
        reasons.append("Requires supplemental oxygen")
    if patient_data.comorbidities.depression_anxiety:
        comorbidity_score += 3
        reasons.append("Depression/anxiety present")
    if patient_data.comorbidities.musculoskeletal_limitations:
        comorbidity_score += 3
        reasons.append("Musculoskeletal limitations present")
    if patient_data.comorbidities.cardiac_disease and patient_data.comorbidities.cardiac_stable:
        comorbidity_score += 2
        reasons.append("Stable cardiac disease")
    if bmi < 18.5 or bmi > 35:
        comorbidity_score += 2
        reasons.append(f"BMI outside normal range ({bmi})")
    
    criteria_scores['comorbidities'] = comorbidity_score
    total_score += comorbidity_score
    
    # 5. Smoking Status (0-5 points)
    smoking_score = 0
    if patient_data.demographics.smoking_status == "Current":
        smoking_score += 0
        reasons.append("Current smoker - mandatory smoking cessation counseling integrated")
        recommendations.append("Smoking cessation counseling is mandatory before starting pulmonary rehabilitation")
        recommendations.append("Refer to smoking cessation program immediately")
    elif patient_data.demographics.smoking_status == "Former":
        smoking_score += 5
        reasons.append("Former smoker - successful cessation")
    elif patient_data.demographics.smoking_status == "Never":
        smoking_score += 3
        reasons.append("Never smoker")
    
    criteria_scores['smoking_status'] = smoking_score
    total_score += smoking_score
    
    # Determine Eligibility (threshold: 20 points)
    eligible = total_score >= 20
    
    # Determine Risk Priority - Updated threshold
    if total_score >= 55:
        risk_priority = "High"
        recommendations.append("High priority for immediate pulmonary rehabilitation")
        recommendations.append("Consider intensive program with close monitoring")
    elif total_score >= 40:
        risk_priority = "Medium"
        recommendations.append("Moderate priority for pulmonary rehabilitation")
        recommendations.append("Standard rehabilitation program recommended")
    elif total_score >= 20:
        risk_priority = "Low"
        recommendations.append("Eligible for pulmonary rehabilitation")
        recommendations.append("May benefit from group-based program")
    else:
        risk_priority = "Not Eligible"
        recommendations.append("Does not currently meet criteria for pulmonary rehabilitation")
        recommendations.append("Consider reassessment if condition worsens or after treatment optimization")
    
    # General Recommendations
    if patient_data.comorbidities.depression_anxiety:
        recommendations.append("Include psychological support in rehabilitation plan")
    if patient_data.comorbidities.oxygen_therapy:
        recommendations.append("Ensure oxygen therapy optimization during exercise")
    if patient_data.functional_assessment.six_minute_walk_distance_meters and patient_data.functional_assessment.six_minute_walk_distance_meters < 300:
        recommendations.append("Start with low-intensity exercises and progress gradually")
    
    return AssessmentResult(
        eligible=eligible,
        risk_priority=risk_priority,
        total_score=round(total_score, 1),
        eligibility_reasons=reasons,
        criteria_scores=criteria_scores,
        recommendations=recommendations
    )

# ============= API ENDPOINTS =============

@api_router.post("/patients", response_model=Patient)
async def create_patient(patient_data: PatientCreate, assessed_by: str = "Clinician"):
    """Create new patient and perform assessment"""
    
    # Perform assessment
    assessment = assess_patient(patient_data, assessed_by)
    
    # Create patient document
    patient_dict = patient_data.dict()
    patient_dict['assessment_result'] = assessment.dict()
    patient_dict['created_at'] = datetime.utcnow()
    patient_dict['updated_at'] = datetime.utcnow()
    patient_dict['assessed_by'] = assessed_by
    
    # Calculate and store BMI
    patient_dict['demographics']['bmi'] = calculate_bmi(
        patient_dict['demographics']['height_cm'],
        patient_dict['demographics']['weight_kg']
    )
    
    result = await db.patients.insert_one(patient_dict)
    patient_dict['id'] = str(result.inserted_id)
    
    return Patient(**patient_dict)

@api_router.get("/patients", response_model=List[Patient])
async def get_all_patients():
    """Get all patients"""
    patients = await db.patients.find().sort('created_at', -1).to_list(1000)
    for patient in patients:
        patient['id'] = str(patient.pop('_id'))
    return [Patient(**patient) for patient in patients]

@api_router.get("/patients/{patient_id}", response_model=Patient)
async def get_patient(patient_id: str):
    """Get specific patient by ID"""
    try:
        patient = await db.patients.find_one({'_id': ObjectId(patient_id)})
        if not patient:
            raise HTTPException(status_code=404, detail="Patient not found")
        patient['id'] = str(patient.pop('_id'))
        return Patient(**patient)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@api_router.put("/patients/{patient_id}", response_model=Patient)
async def update_patient(patient_id: str, patient_data: PatientCreate, assessed_by: str = "Clinician"):
    """Update patient and re-assess"""
    try:
        # Perform new assessment
        assessment = assess_patient(patient_data, assessed_by)
        
        # Update patient document
        patient_dict = patient_data.dict()
        patient_dict['assessment_result'] = assessment.dict()
        patient_dict['updated_at'] = datetime.utcnow()
        patient_dict['assessed_by'] = assessed_by
        
        # Calculate and store BMI
        patient_dict['demographics']['bmi'] = calculate_bmi(
            patient_dict['demographics']['height_cm'],
            patient_dict['demographics']['weight_kg']
        )
        
        result = await db.patients.update_one(
            {'_id': ObjectId(patient_id)},
            {'$set': patient_dict}
        )
        
        if result.matched_count == 0:
            raise HTTPException(status_code=404, detail="Patient not found")
        
        # Fetch updated patient
        updated_patient = await db.patients.find_one({'_id': ObjectId(patient_id)})
        updated_patient['id'] = str(updated_patient.pop('_id'))
        
        return Patient(**updated_patient)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@api_router.delete("/patients/{patient_id}")
async def delete_patient(patient_id: str):
    """Delete patient"""
    try:
        result = await db.patients.delete_one({'_id': ObjectId(patient_id)})
        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Patient not found")
        return {"message": "Patient deleted successfully"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@api_router.get("/stats")
async def get_statistics():
    """Get overall statistics"""
    total_patients = await db.patients.count_documents({})
    eligible_patients = await db.patients.count_documents({'assessment_result.eligible': True})
    high_priority = await db.patients.count_documents({'assessment_result.risk_priority': 'High'})
    medium_priority = await db.patients.count_documents({'assessment_result.risk_priority': 'Medium'})
    low_priority = await db.patients.count_documents({'assessment_result.risk_priority': 'Low'})
    
    return {
        'total_patients': total_patients,
        'eligible_patients': eligible_patients,
        'not_eligible': total_patients - eligible_patients,
        'high_priority': high_priority,
        'medium_priority': medium_priority,
        'low_priority': low_priority
    }

@api_router.get("/")
async def root():
    return {"message": "Pulmonary Rehabilitation Recruitment API", "version": "1.0"}

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
   allow_origins=["*", "https://expo12.netlify.app"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
