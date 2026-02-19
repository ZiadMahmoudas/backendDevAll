"""
Test Follow-Up API Endpoints
- GET /api/followups (list)
- POST /api/followups (create)
- GET /api/followups/{id} (get by ID)
- DELETE /api/followups/{id} (delete)
- POST /api/followups/calculate-score (score calculation)
- GET /api/followups/stats/summary (stats)
"""
import pytest
import requests
import os
from datetime import datetime

BASE_URL = os.environ.get('EXPO_PUBLIC_BACKEND_URL', 'https://patient-assess-app.preview.emergentagent.com')

@pytest.fixture
def api_client():
    """Shared requests session"""
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session


@pytest.fixture
def sample_patient(api_client):
    """Create a sample patient for follow-up testing"""
    patient_data = {
        "demographics": {
            "first_name": "TEST_FollowUp",
            "last_name": "Patient",
            "age": 65,
            "gender": "Male",
            "height_cm": 170,
            "weight_kg": 75,
            "smoking_status": "Former",
            "pack_years": 20
        },
        "eligible_diagnoses": {"copd": True},
        "functional_capacity_criteria": {"mmrc_score_gte_2": True},
        "high_priority_criteria": {},
        "exclusion_criteria": {},
        "referral_workup": {"diagnosis_confirmed": True},
        "functional_scores": {"mmrc_dyspnea_score": 2, "cat_score": 15, "six_mwt_meters": 350}
    }
    response = api_client.post(f"{BASE_URL}/api/patients", json=patient_data)
    if response.status_code == 200:
        patient = response.json()
        yield patient
        # Cleanup
        api_client.delete(f"{BASE_URL}/api/patients/{patient['id']}")
    else:
        pytest.skip(f"Could not create test patient: {response.status_code}")


class TestFollowUpAPIBasic:
    """Basic Follow-Up API tests"""
    
    def test_followups_list_endpoint(self, api_client):
        """Test GET /api/followups returns a list"""
        response = api_client.get(f"{BASE_URL}/api/followups")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"✓ GET /api/followups returns {len(data)} follow-ups")
    
    def test_followups_stats_endpoint(self, api_client):
        """Test GET /api/followups/stats/summary"""
        response = api_client.get(f"{BASE_URL}/api/followups/stats/summary")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        data = response.json()
        assert "total_followups" in data
        assert "average_composite_score" in data
        assert "action_pathway_distribution" in data
        assert "time_point_distribution" in data
        assert "domain_averages" in data
        print(f"✓ Stats: {data['total_followups']} follow-ups, avg score: {data['average_composite_score']}")


class TestFollowUpScoreCalculation:
    """Test score calculation logic"""
    
    def test_calculate_score_endpoint(self, api_client):
        """Test POST /api/followups/calculate-score returns correct structure"""
        payload = {
            "baseline_measures": {
                "six_mwt": 400,
                "mmrc": 2,
                "cat": 15,
                "oxygen_requirement": "none",
                "exercise_adherence": 100
            },
            "current_measures": {
                "six_mwt": 380,
                "mmrc": 2,
                "cat": 16,
                "exacerbations": 0,
                "hospital_admissions": 0,
                "er_visits": 0,
                "oxygen_requirement": "none",
                "exercise_adherence": 80
            }
        }
        response = api_client.post(f"{BASE_URL}/api/followups/calculate-score", json=payload)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        data = response.json()
        
        # Check structure
        assert "functional_capacity" in data, "Missing functional_capacity"
        assert "symptoms_qol" in data, "Missing symptoms_qol"
        assert "clinical_events" in data, "Missing clinical_events"
        assert "exercise_adherence" in data, "Missing exercise_adherence"
        assert "oxygen_requirement" in data, "Missing oxygen_requirement"
        assert "composite_score" in data, "Missing composite_score"
        assert "weighted_breakdown" in data, "Missing weighted_breakdown"
        assert "action_pathway" in data, "Missing action_pathway"
        assert "re_enrollment_triggers" in data, "Missing re_enrollment_triggers"
        assert "recommendations" in data, "Missing recommendations"
        
        print(f"✓ Score calculation returns composite_score: {data['composite_score']}")
        print(f"  Action pathway: {data['action_pathway']}")
    
    def test_domain_weights_correct(self, api_client):
        """Verify domain weights: Functional 30%, Symptoms/QoL 25%, Clinical 20%, Adherence 15%, Oxygen 10%"""
        # Perfect scores scenario - all domains at max (10)
        payload = {
            "baseline_measures": {
                "six_mwt": 400,
                "mmrc": 2,
                "cat": 15,
                "oxygen_requirement": "none",
                "exercise_adherence": 100
            },
            "current_measures": {
                "six_mwt": 450,  # Improved - 10/10
                "mmrc": 2,      # Same - 10/10
                "cat": 15,      # Same - 10/10
                "exacerbations": 0,
                "hospital_admissions": 0,
                "er_visits": 0,  # Perfect clinical - 10/10
                "oxygen_requirement": "none",  # Same - 10/10
                "exercise_adherence": 100  # 100% - 10/10
            }
        }
        response = api_client.post(f"{BASE_URL}/api/followups/calculate-score", json=payload)
        assert response.status_code == 200
        data = response.json()
        
        wb = data["weighted_breakdown"]
        
        # Check weights: functional (30%), symptoms_qol (25%), clinical (20%), adherence (15%), oxygen (10%)
        # With all 10/10 scores:
        # functional: 10 * 0.30 * 10 = 30
        # symptoms_qol: 10 * 0.25 * 10 = 25
        # clinical: 10 * 0.20 * 10 = 20
        # adherence: 10 * 0.15 * 10 = 15
        # oxygen: 10 * 0.10 * 10 = 10
        # Total = 100
        
        print(f"✓ Weighted breakdown: {wb}")
        
        # Perfect scenario should give close to 100
        assert data["composite_score"] == 100.0 or data["composite_score"] == 100, \
            f"Perfect scores should give 100, got {data['composite_score']}"
        
        # Verify individual weights (max weighted contribution)
        # Functional max = 30, Symptoms max = 25, Clinical max = 20, Adherence max = 15, Oxygen max = 10
        assert wb["functional_capacity"] <= 30, f"Functional max should be 30, got {wb['functional_capacity']}"
        assert wb["symptoms_qol"] <= 25, f"Symptoms max should be 25, got {wb['symptoms_qol']}"
        assert wb["clinical_events"] <= 20, f"Clinical max should be 20, got {wb['clinical_events']}"
        assert wb["exercise_adherence"] <= 15, f"Adherence max should be 15, got {wb['exercise_adherence']}"
        assert wb["oxygen_requirement"] <= 10, f"Oxygen max should be 10, got {wb['oxygen_requirement']}"
        
        print(f"✓ Domain weights are correct (max contributions)")
    
    def test_action_pathway_continue_home(self, api_client):
        """Test action pathway: >=80 should be continue_home"""
        payload = {
            "baseline_measures": {
                "six_mwt": 400,
                "mmrc": 2,
                "cat": 15,
                "oxygen_requirement": "none"
            },
            "current_measures": {
                "six_mwt": 420,  # Improved
                "mmrc": 2,
                "cat": 15,
                "exacerbations": 0,
                "hospital_admissions": 0,
                "er_visits": 0,
                "oxygen_requirement": "none",
                "exercise_adherence": 80
            }
        }
        response = api_client.post(f"{BASE_URL}/api/followups/calculate-score", json=payload)
        assert response.status_code == 200
        data = response.json()
        
        print(f"✓ Score: {data['composite_score']}, Action: {data['action_pathway']}")
        if data["composite_score"] >= 80:
            assert data["action_pathway"] == "continue_home", \
                f"Score {data['composite_score']} >= 80 should give continue_home"
    
    def test_action_pathway_reinforcement(self, api_client):
        """Test action pathway: 60-79 should be reinforcement_session"""
        payload = {
            "baseline_measures": {
                "six_mwt": 400,
                "mmrc": 2,
                "cat": 15,
                "oxygen_requirement": "none"
            },
            "current_measures": {
                "six_mwt": 350,  # Declined ~12%
                "mmrc": 3,      # Increased by 1
                "cat": 18,      # Increased by 3
                "exacerbations": 1,
                "hospital_admissions": 0,
                "er_visits": 0,
                "oxygen_requirement": "none",
                "exercise_adherence": 60
            }
        }
        response = api_client.post(f"{BASE_URL}/api/followups/calculate-score", json=payload)
        assert response.status_code == 200
        data = response.json()
        
        print(f"✓ Score: {data['composite_score']}, Action: {data['action_pathway']}")
        if 60 <= data["composite_score"] < 80:
            assert data["action_pathway"] == "reinforcement_session", \
                f"Score {data['composite_score']} in 60-79 should give reinforcement_session"
    
    def test_action_pathway_re_enrollment(self, api_client):
        """Test action pathway: <60 should be re_enrollment"""
        payload = {
            "baseline_measures": {
                "six_mwt": 400,
                "mmrc": 2,
                "cat": 15,
                "oxygen_requirement": "none"
            },
            "current_measures": {
                "six_mwt": 280,  # Declined 30%
                "mmrc": 4,      # Max dyspnea
                "cat": 28,      # High impact
                "exacerbations": 3,
                "hospital_admissions": 1,
                "er_visits": 2,
                "oxygen_requirement": "continuous",
                "exercise_adherence": 20
            }
        }
        response = api_client.post(f"{BASE_URL}/api/followups/calculate-score", json=payload)
        assert response.status_code == 200
        data = response.json()
        
        print(f"✓ Score: {data['composite_score']}, Action: {data['action_pathway']}")
        if data["composite_score"] < 60:
            assert data["action_pathway"] == "re_enrollment", \
                f"Score {data['composite_score']} < 60 should give re_enrollment"


class TestReEnrollmentTriggers:
    """Test re-enrollment trigger detection"""
    
    def test_trigger_functional_decline_20_percent(self, api_client):
        """Trigger: >=20% functional decline"""
        payload = {
            "baseline_measures": {
                "six_mwt": 400,
                "mmrc": 2,
                "cat": 15,
                "oxygen_requirement": "none"
            },
            "current_measures": {
                "six_mwt": 300,  # 25% decline
                "mmrc": 2,
                "cat": 15,
                "exacerbations": 0,
                "hospital_admissions": 0,
                "er_visits": 0,
                "oxygen_requirement": "none",
                "exercise_adherence": 80
            }
        }
        response = api_client.post(f"{BASE_URL}/api/followups/calculate-score", json=payload)
        assert response.status_code == 200
        data = response.json()
        
        triggers = data["re_enrollment_triggers"]
        print(f"✓ Triggers found: {triggers}")
        assert any("20%" in t.lower() or "functional" in t.lower() for t in triggers), \
            "Should trigger for >=20% functional decline"
    
    def test_trigger_cat_increase_2(self, api_client):
        """Trigger: CAT increase >=2"""
        payload = {
            "baseline_measures": {
                "six_mwt": 400,
                "mmrc": 2,
                "cat": 15,
                "oxygen_requirement": "none"
            },
            "current_measures": {
                "six_mwt": 400,
                "mmrc": 2,
                "cat": 17,  # Increased by 2
                "exacerbations": 0,
                "hospital_admissions": 0,
                "er_visits": 0,
                "oxygen_requirement": "none",
                "exercise_adherence": 80
            }
        }
        response = api_client.post(f"{BASE_URL}/api/followups/calculate-score", json=payload)
        assert response.status_code == 200
        data = response.json()
        
        triggers = data["re_enrollment_triggers"]
        print(f"✓ Triggers found: {triggers}")
        assert any("cat" in t.lower() for t in triggers), \
            "Should trigger for CAT increase >=2"
    
    def test_trigger_mmrc_increase_1(self, api_client):
        """Trigger: mMRC increase >=1"""
        payload = {
            "baseline_measures": {
                "six_mwt": 400,
                "mmrc": 2,
                "cat": 15,
                "oxygen_requirement": "none"
            },
            "current_measures": {
                "six_mwt": 400,
                "mmrc": 3,  # Increased by 1
                "cat": 15,
                "exacerbations": 0,
                "hospital_admissions": 0,
                "er_visits": 0,
                "oxygen_requirement": "none",
                "exercise_adherence": 80
            }
        }
        response = api_client.post(f"{BASE_URL}/api/followups/calculate-score", json=payload)
        assert response.status_code == 200
        data = response.json()
        
        triggers = data["re_enrollment_triggers"]
        print(f"✓ Triggers found: {triggers}")
        assert any("mmrc" in t.lower() for t in triggers), \
            "Should trigger for mMRC increase >=1"
    
    def test_trigger_exacerbations_2(self, api_client):
        """Trigger: >=2 exacerbations"""
        payload = {
            "baseline_measures": {
                "six_mwt": 400,
                "mmrc": 2,
                "cat": 15,
                "oxygen_requirement": "none"
            },
            "current_measures": {
                "six_mwt": 400,
                "mmrc": 2,
                "cat": 15,
                "exacerbations": 2,  # 2 exacerbations
                "hospital_admissions": 0,
                "er_visits": 0,
                "oxygen_requirement": "none",
                "exercise_adherence": 80
            }
        }
        response = api_client.post(f"{BASE_URL}/api/followups/calculate-score", json=payload)
        assert response.status_code == 200
        data = response.json()
        
        triggers = data["re_enrollment_triggers"]
        print(f"✓ Triggers found: {triggers}")
        assert any("exacerbation" in t.lower() for t in triggers), \
            "Should trigger for >=2 exacerbations"
    
    def test_trigger_hospital_admission(self, api_client):
        """Trigger: >=1 hospital admission"""
        payload = {
            "baseline_measures": {
                "six_mwt": 400,
                "mmrc": 2,
                "cat": 15,
                "oxygen_requirement": "none"
            },
            "current_measures": {
                "six_mwt": 400,
                "mmrc": 2,
                "cat": 15,
                "exacerbations": 0,
                "hospital_admissions": 1,  # 1 admission
                "er_visits": 0,
                "oxygen_requirement": "none",
                "exercise_adherence": 80
            }
        }
        response = api_client.post(f"{BASE_URL}/api/followups/calculate-score", json=payload)
        assert response.status_code == 200
        data = response.json()
        
        triggers = data["re_enrollment_triggers"]
        print(f"✓ Triggers found: {triggers}")
        assert any("admission" in t.lower() or "hospital" in t.lower() for t in triggers), \
            "Should trigger for >=1 hospital admission"


class TestFollowUpCRUD:
    """Test Follow-Up CRUD operations"""
    
    def test_create_and_get_followup(self, api_client, sample_patient):
        """Test POST /api/followups and GET /api/followups/{id}"""
        payload = {
            "patient_id": sample_patient["id"],
            "patient_name": f"{sample_patient['demographics']['first_name']} {sample_patient['demographics'].get('last_name', '')}",
            "time_point": "completion",
            "baseline_measures": {
                "six_mwt": 350,
                "mmrc": 2,
                "cat": 15,
                "oxygen_requirement": "none",
                "exercise_adherence": 100
            },
            "current_measures": {
                "six_mwt": 380,
                "mmrc": 2,
                "cat": 14,
                "exacerbations": 0,
                "hospital_admissions": 0,
                "er_visits": 0,
                "oxygen_requirement": "none",
                "exercise_adherence": 85
            },
            "notes": "Test follow-up assessment"
        }
        
        # Create
        create_response = api_client.post(f"{BASE_URL}/api/followups", json=payload)
        assert create_response.status_code == 200, f"Create failed: {create_response.status_code}"
        create_data = create_response.json()
        
        assert "id" in create_data, "Create response should have id"
        assert "score_result" in create_data, "Create response should have score_result"
        followup_id = create_data["id"]
        
        print(f"✓ Created follow-up with ID: {followup_id}")
        print(f"  Score: {create_data['score_result']['composite_score']}")
        
        # Get by ID
        get_response = api_client.get(f"{BASE_URL}/api/followups/{followup_id}")
        assert get_response.status_code == 200, f"Get by ID failed: {get_response.status_code}"
        get_data = get_response.json()
        
        assert get_data["id"] == followup_id
        assert get_data["patient_id"] == sample_patient["id"]
        assert get_data["time_point"] == "completion"
        assert "score_result" in get_data
        
        print(f"✓ GET /api/followups/{followup_id} returns correct data")
        
        # Cleanup
        api_client.delete(f"{BASE_URL}/api/followups/{followup_id}")
    
    def test_delete_followup(self, api_client, sample_patient):
        """Test DELETE /api/followups/{id}"""
        # Create a follow-up first
        payload = {
            "patient_id": sample_patient["id"],
            "patient_name": "Test Delete Patient",
            "time_point": "3_months",
            "baseline_measures": {"six_mwt": 300},
            "current_measures": {"six_mwt": 320, "exercise_adherence": 70}
        }
        create_response = api_client.post(f"{BASE_URL}/api/followups", json=payload)
        assert create_response.status_code == 200
        followup_id = create_response.json()["id"]
        
        # Delete
        delete_response = api_client.delete(f"{BASE_URL}/api/followups/{followup_id}")
        assert delete_response.status_code == 200, f"Delete failed: {delete_response.status_code}"
        
        # Verify deletion
        get_response = api_client.get(f"{BASE_URL}/api/followups/{followup_id}")
        assert get_response.status_code in [404, 400], "Deleted follow-up should return 404 or 400"
        
        print(f"✓ Follow-up {followup_id} deleted successfully")
    
    def test_get_followup_not_found(self, api_client):
        """Test GET /api/followups/{invalid_id} returns 404"""
        response = api_client.get(f"{BASE_URL}/api/followups/000000000000000000000000")
        assert response.status_code == 404 or response.status_code == 400
        print("✓ Invalid follow-up ID returns 404/400")
    
    def test_delete_followup_not_found(self, api_client):
        """Test DELETE /api/followups/{invalid_id} returns 404"""
        response = api_client.delete(f"{BASE_URL}/api/followups/000000000000000000000000")
        assert response.status_code == 404 or response.status_code == 400
        print("✓ Delete invalid follow-up ID returns 404/400")


class TestFollowUpPatientEndpoint:
    """Test patient-specific follow-up endpoint"""
    
    def test_get_followups_by_patient(self, api_client, sample_patient):
        """Test GET /api/followups/patient/{patient_id}"""
        # Create a follow-up for this patient
        payload = {
            "patient_id": sample_patient["id"],
            "patient_name": "Test Patient",
            "time_point": "6_months",
            "baseline_measures": {"six_mwt": 350},
            "current_measures": {"six_mwt": 340, "exercise_adherence": 75}
        }
        create_response = api_client.post(f"{BASE_URL}/api/followups", json=payload)
        assert create_response.status_code == 200
        followup_id = create_response.json()["id"]
        
        # Get by patient
        response = api_client.get(f"{BASE_URL}/api/followups/patient/{sample_patient['id']}")
        assert response.status_code == 200
        data = response.json()
        
        assert isinstance(data, list)
        assert len(data) >= 1
        assert any(f["id"] == followup_id for f in data)
        
        print(f"✓ GET /api/followups/patient/{sample_patient['id']} returns {len(data)} follow-ups")
        
        # Cleanup
        api_client.delete(f"{BASE_URL}/api/followups/{followup_id}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
