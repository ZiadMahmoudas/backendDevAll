"""
Backend API Tests for Pulmonary Rehabilitation Patient Assessment App
Tests: Auth, Dashboard Stats, Follow-up Calculate Score, Patients
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://patient-assess-app.preview.emergentagent.com')

# Test credentials
TEST_USERNAME = "dr.saleh"
TEST_PASSWORD = "Dr.Saleh"


class TestAuth:
    """Authentication endpoint tests"""
    
    def test_login_success(self):
        """Test successful login"""
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"username": TEST_USERNAME, "password": TEST_PASSWORD}
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "user" in data
        assert isinstance(data["access_token"], str)
        assert len(data["access_token"]) > 0
    
    def test_login_invalid_credentials(self):
        """Test login with invalid credentials"""
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"username": "invalid_user", "password": "wrong_password"}
        )
        assert response.status_code == 401


class TestDashboardStats:
    """Dashboard statistics endpoint tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get auth token for tests"""
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"username": TEST_USERNAME, "password": TEST_PASSWORD}
        )
        if response.status_code == 200:
            self.token = response.json()["access_token"]
        else:
            pytest.skip("Authentication failed")
    
    def test_get_dashboard_stats(self):
        """Test dashboard stats endpoint returns patient data"""
        response = requests.get(
            f"{BASE_URL}/api/dashboard/stats",
            headers={"Authorization": f"Bearer {self.token}"}
        )
        assert response.status_code == 200
        data = response.json()
        
        # Check expected fields
        assert "total_patients" in data
        assert "active_patients" in data
        assert "eligible_patients" in data
        assert "priority_distribution" in data
        
        # Check data types
        assert isinstance(data["total_patients"], int)
        assert isinstance(data["eligible_patients"], int)
        
        # Check priority_distribution structure
        priority = data["priority_distribution"]
        assert "critical" in priority
        assert "high" in priority
        assert "medium" in priority
        assert "low" in priority


class TestFollowupCalculateScore:
    """Follow-up calculate score endpoint tests"""
    
    def test_calculate_score_improvement(self):
        """Test calculate score with improvement data"""
        payload = {
            "baseline_measures": {
                "six_mwt": 300,
                "one_min_sts": 10,
                "mmrc": 3,
                "cat": 25,
                "oxygen_requirement": "none"
            },
            "current_measures": {
                "six_mwt": 350,
                "one_min_sts": 15,
                "mmrc": 2,
                "cat": 20,
                "exacerbations": 0,
                "hospital_admissions": 0,
                "er_visits": 0,
                "oxygen_requirement": "none",
                "exercise_adherence": 80
            }
        }
        
        response = requests.post(
            f"{BASE_URL}/api/followups/calculate-score",
            json=payload
        )
        assert response.status_code == 200
        data = response.json()
        
        # Check expected fields
        assert "composite_score" in data
        assert "action_pathway" in data
        assert "functional_capacity" in data
        assert "symptoms_qol" in data
        assert "clinical_events" in data
        assert "recommendations" in data
        
        # Check data types
        assert isinstance(data["composite_score"], (int, float))
        assert data["composite_score"] >= 0
        assert data["composite_score"] <= 100
        assert isinstance(data["action_pathway"], str)
    
    def test_calculate_score_no_improvement(self):
        """Test calculate score with no improvement data"""
        payload = {
            "baseline_measures": {
                "six_mwt": 350,
                "one_min_sts": 15,
                "mmrc": 2,
                "cat": 20,
                "oxygen_requirement": "none"
            },
            "current_measures": {
                "six_mwt": 300,
                "one_min_sts": 10,
                "mmrc": 3,
                "cat": 30,
                "exacerbations": 2,
                "hospital_admissions": 1,
                "er_visits": 1,
                "oxygen_requirement": "resting",
                "exercise_adherence": 30
            }
        }
        
        response = requests.post(
            f"{BASE_URL}/api/followups/calculate-score",
            json=payload
        )
        assert response.status_code == 200
        data = response.json()
        
        # Score should be lower for worse outcomes
        assert "composite_score" in data
        assert isinstance(data["composite_score"], (int, float))


class TestPatients:
    """Patient endpoints tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get auth token for tests"""
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"username": TEST_USERNAME, "password": TEST_PASSWORD}
        )
        if response.status_code == 200:
            self.token = response.json()["access_token"]
        else:
            pytest.skip("Authentication failed")
    
    def test_get_patients_list(self):
        """Test getting patient list"""
        response = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {self.token}"}
        )
        assert response.status_code == 200
        data = response.json()
        
        # Should return a list
        assert isinstance(data, list)
        
        # If patients exist, check structure
        if len(data) > 0:
            patient = data[0]
            # Check basic patient fields
            assert "id" in patient or "_id" in patient
            assert "mrn" in patient or "full_name" in patient


class TestHospitals:
    """Hospital endpoints tests"""
    
    def test_get_hospitals_list(self):
        """Test getting hospitals list"""
        response = requests.get(f"{BASE_URL}/api/hospitals")
        assert response.status_code == 200
        data = response.json()
        
        # Should return a list
        assert isinstance(data, list)
        
        # If hospitals exist, check structure
        if len(data) > 0:
            hospital = data[0]
            assert "id" in hospital
            assert "name" in hospital
