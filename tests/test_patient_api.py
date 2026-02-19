"""
Backend API Tests for Pulmonary Rehabilitation App
Tests: Authentication (Dr.Saleh login), Patient CRUD, Priority Level filtering
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://patient-assess-app.preview.emergentagent.com').rstrip('/')

# Default test credentials
DEFAULT_USERNAME = "Dr.Saleh"
DEFAULT_PASSWORD = "Dr.Saleh"

class TestAuthentication:
    """Authentication endpoint tests with default Dr.Saleh credentials"""
    
    def test_login_default_credentials(self):
        """Test login with Dr.Saleh/Dr.Saleh credentials"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "username": DEFAULT_USERNAME,
            "password": DEFAULT_PASSWORD
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        
        data = response.json()
        assert "access_token" in data, "No access_token in response"
        assert "user" in data, "No user in response"
        assert data["user"]["username"] == DEFAULT_USERNAME.lower(), f"Username mismatch: {data['user']['username']}"
        print(f"✓ Login successful for {DEFAULT_USERNAME}")
    
    def test_login_invalid_credentials(self):
        """Test login with wrong credentials returns 401"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "username": "wrong_user",
            "password": "wrong_pass"
        })
        assert response.status_code == 401, f"Expected 401, got {response.status_code}"
        print("✓ Invalid credentials correctly rejected")


class TestPatientCRUD:
    """Patient CRUD operations tests"""
    
    @pytest.fixture
    def auth_token(self):
        """Get auth token for authenticated requests"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "username": DEFAULT_USERNAME,
            "password": DEFAULT_PASSWORD
        })
        if response.status_code == 200:
            return response.json()["access_token"]
        pytest.skip("Authentication failed")
    
    def test_get_all_patients(self):
        """Test GET /api/patients returns patient list"""
        response = requests.get(f"{BASE_URL}/api/patients")
        assert response.status_code == 200, f"Failed to get patients: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"✓ GET /api/patients returns {len(data)} patients")
    
    def test_create_patient_high_priority(self):
        """Test POST /api/patients creates patient with correct priority_level"""
        # Create a high priority patient (COPD + hospitalization + high functional impairment)
        patient_data = {
            "demographics": {
                "first_name": "TEST_HighPriority",
                "last_name": "Patient",
                "age": 65,
                "gender": "Male",
                "height_cm": 175,
                "weight_kg": 80,
                "smoking_status": "Former",
                "pack_years": 30
            },
            "eligible_diagnoses": {
                "copd": True,
                "interstitial_lung_disease": False,
                "bronchiectasis": False,
                "pulmonary_hypertension": False,
                "severe_asthma": False,
                "post_covid_lung_disease": False,
                "pre_post_lung_surgery": False,
                "lung_transplant_candidate": False
            },
            "functional_capacity_criteria": {
                "mmrc_score_gte_2": True,
                "six_mwd_less_80_predicted": True,
                "six_mwd_less_350_400m": True,
                "adl_limitation": True,
                "recurrent_exacerbations_deconditioning": True,
                "persistent_exercise_intolerance": True
            },
            "high_priority_criteria": {
                "recent_hospitalization_4_8_weeks": True,
                "frequent_exacerbations_gte_2_year": True,
                "rapid_functional_decline": True,
                "oxygen_dependent_reduced_tolerance": True,
                "pre_lung_transplant_evaluation": False
            },
            "exclusion_criteria": {
                "unstable_cardiac_disease": False,
                "recent_mi_less_6_weeks": False,
                "uncontrolled_arrhythmia": False,
                "severe_cognitive_impairment": False,
                "severe_musculoskeletal_limitation": False,
                "disability_neurological_conditions": False,
                "acute_infection": False
            },
            "referral_workup": {
                "diagnosis_confirmed": True,
                "baseline_mmrc": True,
                "baseline_6mwd": True,
                "oxygen_assessment": True,
                "recent_pfts": True,
                "stable_medical_therapy": True
            },
            "functional_scores": {
                "mmrc_dyspnea_score": 3,
                "cat_score": 30,
                "six_mwt_meters": 280
            },
            "comorbidities_risk_factors": {
                "oxygen_therapy_required": True,
                "exacerbations_gte_2_per_year": True,
                "depression_anxiety": True,
                "musculoskeletal_limitations": False,
                "stable_cardiac_disease": False,
                "bmi_abnormal": False
            },
            "notes": "Test high priority patient"
        }
        
        response = requests.post(f"{BASE_URL}/api/patients", json=patient_data)
        assert response.status_code == 200, f"Failed to create patient: {response.text}"
        
        data = response.json()
        assert "id" in data, "No patient ID returned"
        assert data["assessment_result"]["eligible"] == True, "Patient should be eligible"
        assert "High" in data["assessment_result"]["priority_level"], \
            f"Expected High Priority, got: {data['assessment_result']['priority_level']}"
        
        patient_id = data["id"]
        print(f"✓ Created high priority patient: {patient_id}")
        print(f"  Priority Level: {data['assessment_result']['priority_level']}")
        print(f"  Total Score: {data['assessment_result']['total_score']}")
        
        # Cleanup - delete test patient
        requests.delete(f"{BASE_URL}/api/patients/{patient_id}")
    
    def test_create_patient_moderate_priority(self):
        """Test POST /api/patients creates moderate priority patient"""
        patient_data = {
            "demographics": {
                "first_name": "TEST_ModeratePriority",
                "last_name": "Patient",
                "age": 55,
                "gender": "Female",
                "height_cm": 160,
                "weight_kg": 65,
                "smoking_status": "Never",
                "pack_years": 0
            },
            "eligible_diagnoses": {
                "copd": True,
                "interstitial_lung_disease": False,
                "bronchiectasis": False,
                "pulmonary_hypertension": False,
                "severe_asthma": False,
                "post_covid_lung_disease": False,
                "pre_post_lung_surgery": False,
                "lung_transplant_candidate": False
            },
            "functional_capacity_criteria": {
                "mmrc_score_gte_2": True,
                "six_mwd_less_80_predicted": False,
                "six_mwd_less_350_400m": False,
                "adl_limitation": False,
                "recurrent_exacerbations_deconditioning": False,
                "persistent_exercise_intolerance": False
            },
            "high_priority_criteria": {
                "recent_hospitalization_4_8_weeks": False,
                "frequent_exacerbations_gte_2_year": False,
                "rapid_functional_decline": False,
                "oxygen_dependent_reduced_tolerance": False,
                "pre_lung_transplant_evaluation": False
            },
            "exclusion_criteria": {
                "unstable_cardiac_disease": False,
                "recent_mi_less_6_weeks": False,
                "uncontrolled_arrhythmia": False,
                "severe_cognitive_impairment": False,
                "severe_musculoskeletal_limitation": False,
                "disability_neurological_conditions": False,
                "acute_infection": False
            },
            "referral_workup": {
                "diagnosis_confirmed": True,
                "baseline_mmrc": True,
                "baseline_6mwd": True,
                "oxygen_assessment": True,
                "recent_pfts": True,
                "stable_medical_therapy": True
            },
            "functional_scores": {
                "mmrc_dyspnea_score": 2,
                "cat_score": 20,
                "six_mwt_meters": 380
            },
            "comorbidities_risk_factors": {
                "oxygen_therapy_required": False,
                "exacerbations_gte_2_per_year": True,
                "depression_anxiety": False,
                "musculoskeletal_limitations": False,
                "stable_cardiac_disease": False,
                "bmi_abnormal": False
            },
            "notes": "Test moderate priority patient"
        }
        
        response = requests.post(f"{BASE_URL}/api/patients", json=patient_data)
        assert response.status_code == 200, f"Failed to create patient: {response.text}"
        
        data = response.json()
        patient_id = data["id"]
        print(f"✓ Created patient with priority: {data['assessment_result']['priority_level']}")
        print(f"  Total Score: {data['assessment_result']['total_score']}")
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/patients/{patient_id}")
    
    def test_create_patient_low_priority(self):
        """Test POST /api/patients creates low priority patient (not eligible)"""
        patient_data = {
            "demographics": {
                "first_name": "TEST_LowPriority",
                "last_name": "Patient",
                "age": 45,
                "gender": "Male",
                "height_cm": 180,
                "weight_kg": 75,
                "smoking_status": "Never",
                "pack_years": 0
            },
            "eligible_diagnoses": {
                "copd": False,
                "interstitial_lung_disease": False,
                "bronchiectasis": False,
                "pulmonary_hypertension": False,
                "severe_asthma": False,
                "post_covid_lung_disease": False,
                "pre_post_lung_surgery": False,
                "lung_transplant_candidate": False
            },
            "functional_capacity_criteria": {
                "mmrc_score_gte_2": False,
                "six_mwd_less_80_predicted": False,
                "six_mwd_less_350_400m": False,
                "adl_limitation": False,
                "recurrent_exacerbations_deconditioning": False,
                "persistent_exercise_intolerance": False
            },
            "high_priority_criteria": {
                "recent_hospitalization_4_8_weeks": False,
                "frequent_exacerbations_gte_2_year": False,
                "rapid_functional_decline": False,
                "oxygen_dependent_reduced_tolerance": False,
                "pre_lung_transplant_evaluation": False
            },
            "exclusion_criteria": {
                "unstable_cardiac_disease": False,
                "recent_mi_less_6_weeks": False,
                "uncontrolled_arrhythmia": False,
                "severe_cognitive_impairment": False,
                "severe_musculoskeletal_limitation": False,
                "disability_neurological_conditions": False,
                "acute_infection": False
            },
            "referral_workup": {
                "diagnosis_confirmed": False,
                "baseline_mmrc": False,
                "baseline_6mwd": False,
                "oxygen_assessment": False,
                "recent_pfts": False,
                "stable_medical_therapy": False
            },
            "notes": "Test low priority patient"
        }
        
        response = requests.post(f"{BASE_URL}/api/patients", json=patient_data)
        assert response.status_code == 200, f"Failed to create patient: {response.text}"
        
        data = response.json()
        patient_id = data["id"]
        
        assert data["assessment_result"]["eligible"] == False, "Patient should not be eligible"
        assert data["assessment_result"]["priority_level"] == "Low Priority", \
            f"Expected Low Priority, got: {data['assessment_result']['priority_level']}"
        
        print(f"✓ Created low priority patient: {patient_id}")
        print(f"  Eligible: {data['assessment_result']['eligible']}")
        print(f"  Priority Level: {data['assessment_result']['priority_level']}")
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/patients/{patient_id}")
    
    def test_patient_has_priority_level_field(self):
        """Test that patients returned from GET have priority_level field"""
        response = requests.get(f"{BASE_URL}/api/patients")
        assert response.status_code == 200
        
        data = response.json()
        if len(data) > 0:
            patient = data[0]
            assert "assessment_result" in patient, "No assessment_result in patient"
            assert "priority_level" in patient["assessment_result"], "No priority_level in assessment_result"
            
            priority = patient["assessment_result"]["priority_level"]
            valid_priorities = ["High Priority (Fast-Track)", "High Priority", "Moderate Priority", "Low Priority", "Not Eligible"]
            assert any(p in priority for p in valid_priorities), f"Unexpected priority_level: {priority}"
            
            print(f"✓ Patient has priority_level: {priority}")
        else:
            print("✓ No patients to verify, but API works")


class TestPatientFiltering:
    """Test filtering by priority levels for frontend"""
    
    def test_patients_contain_filterable_priorities(self):
        """Verify patients have proper priority_level for filtering"""
        response = requests.get(f"{BASE_URL}/api/patients")
        assert response.status_code == 200
        
        data = response.json()
        priority_counts = {
            "High": 0,
            "Moderate": 0,
            "Low": 0,
            "Not Eligible": 0
        }
        
        for patient in data:
            priority = patient.get("assessment_result", {}).get("priority_level", "")
            if "High" in priority:
                priority_counts["High"] += 1
            elif "Moderate" in priority:
                priority_counts["Moderate"] += 1
            elif "Low" in priority:
                priority_counts["Low"] += 1
            elif "Not Eligible" in priority:
                priority_counts["Not Eligible"] += 1
        
        print("✓ Priority distribution:")
        for k, v in priority_counts.items():
            print(f"  {k}: {v} patients")


class TestCreatePatientAndVerifyInList:
    """Critical test: Create patient then verify it appears in GET /patients"""
    
    def test_create_and_verify_persistence(self):
        """Test that newly created patient shows up in patient list"""
        # Create a unique test patient
        patient_data = {
            "demographics": {
                "first_name": "TEST_NewPatient",
                "last_name": "ForBugFix",
                "age": 58,
                "gender": "Male",
                "height_cm": 170,
                "weight_kg": 75,
                "smoking_status": "Former",
                "pack_years": 15
            },
            "eligible_diagnoses": {
                "copd": True,
                "interstitial_lung_disease": False,
                "bronchiectasis": False,
                "pulmonary_hypertension": False,
                "severe_asthma": False,
                "post_covid_lung_disease": False,
                "pre_post_lung_surgery": False,
                "lung_transplant_candidate": False
            },
            "functional_capacity_criteria": {
                "mmrc_score_gte_2": True,
                "six_mwd_less_80_predicted": True,
                "six_mwd_less_350_400m": False,
                "adl_limitation": True,
                "recurrent_exacerbations_deconditioning": False,
                "persistent_exercise_intolerance": False
            },
            "high_priority_criteria": {
                "recent_hospitalization_4_8_weeks": True,
                "frequent_exacerbations_gte_2_year": False,
                "rapid_functional_decline": False,
                "oxygen_dependent_reduced_tolerance": False,
                "pre_lung_transplant_evaluation": False
            },
            "exclusion_criteria": {
                "unstable_cardiac_disease": False,
                "recent_mi_less_6_weeks": False,
                "uncontrolled_arrhythmia": False,
                "severe_cognitive_impairment": False,
                "severe_musculoskeletal_limitation": False,
                "disability_neurological_conditions": False,
                "acute_infection": False
            },
            "referral_workup": {
                "diagnosis_confirmed": True,
                "baseline_mmrc": True,
                "baseline_6mwd": True,
                "oxygen_assessment": True,
                "recent_pfts": True,
                "stable_medical_therapy": True
            },
            "functional_scores": {
                "mmrc_dyspnea_score": 3,
                "cat_score": 25,
                "six_mwt_meters": 300
            },
            "comorbidities_risk_factors": {
                "oxygen_therapy_required": True,
                "exacerbations_gte_2_per_year": False,
                "depression_anxiety": False,
                "musculoskeletal_limitations": False,
                "stable_cardiac_disease": False,
                "bmi_abnormal": False
            },
            "notes": "Bug fix verification test"
        }
        
        # Step 1: Create patient
        create_response = requests.post(f"{BASE_URL}/api/patients", json=patient_data)
        assert create_response.status_code == 200, f"Failed to create: {create_response.text}"
        
        created_patient = create_response.json()
        patient_id = created_patient["id"]
        print(f"✓ Created patient with ID: {patient_id}")
        
        # Step 2: Verify patient appears in GET /patients list
        list_response = requests.get(f"{BASE_URL}/api/patients")
        assert list_response.status_code == 200
        
        patients_list = list_response.json()
        patient_ids = [p["id"] for p in patients_list]
        
        assert patient_id in patient_ids, f"Created patient {patient_id} not found in patients list!"
        print(f"✓ Patient {patient_id} verified in patient list")
        
        # Step 3: Verify patient data is correct
        found_patient = next((p for p in patients_list if p["id"] == patient_id), None)
        assert found_patient is not None
        assert found_patient["demographics"]["first_name"] == "TEST_NewPatient"
        assert "priority_level" in found_patient["assessment_result"]
        print(f"✓ Patient data verified: {found_patient['demographics']['first_name']}")
        print(f"  Priority Level: {found_patient['assessment_result']['priority_level']}")
        
        # Step 4: Cleanup
        delete_response = requests.delete(f"{BASE_URL}/api/patients/{patient_id}")
        assert delete_response.status_code == 200
        print(f"✓ Cleaned up test patient")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
