"""
Backend API Tests for Pulmonary Rehabilitation MDT System
Tests: Authentication, Patients, MDT Meetings, Team Notes, Dashboard
"""
import pytest
import requests
import os

# Use PUBLIC URL for testing
BASE_URL = os.environ.get('EXPO_PUBLIC_BACKEND_URL', 'https://patient-assess-app.preview.emergentagent.com')

class TestAuthentication:
    """Test authentication endpoints"""
    
    def test_login_with_default_credentials(self):
        """Test login with Dr.Saleh/Dr.Saleh credentials"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "username": "Dr.Saleh",  # Case-sensitive test
            "password": "Dr.Saleh"
        })
        
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        
        # Validate response structure
        assert "access_token" in data, "No access_token in response"
        assert "user" in data, "No user in response"
        
        # Validate user data
        user = data["user"]
        assert user.get("role") == "Admin", f"Expected role 'Admin', got '{user.get('role')}'"
        assert user.get("full_name") == "Dr. Saleh", f"Full name mismatch"
        
        return data  # Return for other tests to use
    
    def test_login_with_lowercase_username(self):
        """Test login with lowercase username (should work)"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "username": "dr.saleh",
            "password": "Dr.Saleh"
        })
        
        assert response.status_code == 200, f"Login with lowercase failed: {response.text}"
        data = response.json()
        assert data["user"]["role"] == "Admin"
    
    def test_login_invalid_credentials(self):
        """Test login with wrong credentials"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "username": "wrong_user",
            "password": "wrong_pass"
        })
        
        assert response.status_code == 401, f"Expected 401 for invalid credentials, got {response.status_code}"
    
    def test_get_current_user(self, auth_token):
        """Test getting current user info"""
        response = requests.get(f"{BASE_URL}/api/auth/me", headers={
            "Authorization": f"Bearer {auth_token}"
        })
        
        assert response.status_code == 200, f"Get user failed: {response.text}"
        user = response.json()
        assert user.get("role") == "Admin"
        assert "hospital_ids" in user


class TestHospitals:
    """Test hospital endpoints"""
    
    def test_get_hospitals(self):
        """Test getting list of hospitals"""
        response = requests.get(f"{BASE_URL}/api/hospitals")
        
        assert response.status_code == 200, f"Get hospitals failed: {response.text}"
        data = response.json()
        
        assert isinstance(data, list), "Expected list of hospitals"
        assert len(data) > 0, "No hospitals returned"
        
        # Check hospital structure
        hospital = data[0]
        assert "id" in hospital
        assert "name" in hospital
        assert "city" in hospital
    
    def test_select_hospital(self, auth_token):
        """Test selecting a hospital"""
        # First get hospitals
        hospitals_response = requests.get(f"{BASE_URL}/api/hospitals")
        hospitals = hospitals_response.json()
        first_hospital = hospitals[0]
        
        # Select hospital
        response = requests.post(
            f"{BASE_URL}/api/auth/select-hospital?hospital_id={first_hospital['id']}",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        assert response.status_code == 200, f"Select hospital failed: {response.text}"
        data = response.json()
        assert "message" in data
        assert "hospital_name" in data


class TestDashboard:
    """Test dashboard endpoints"""
    
    def test_get_dashboard_stats(self, auth_token):
        """Test getting dashboard statistics"""
        response = requests.get(f"{BASE_URL}/api/dashboard/stats", headers={
            "Authorization": f"Bearer {auth_token}"
        })
        
        assert response.status_code == 200, f"Get dashboard stats failed: {response.text}"
        data = response.json()
        
        # Check required fields
        expected_fields = [
            "total_patients", "active_patients", "followup_patients",
            "completed_programs", "pending_mdt_cases", "approved_patients",
            "scheduled_mdt_meetings", "completed_mdt_meetings"
        ]
        
        for field in expected_fields:
            assert field in data, f"Missing field: {field}"
            assert isinstance(data[field], int), f"Field {field} should be int"
    
    def test_dashboard_stats_with_hospital_filter(self, auth_token):
        """Test dashboard stats filtered by hospital"""
        # Get first hospital
        hospitals = requests.get(f"{BASE_URL}/api/hospitals").json()
        hospital_id = hospitals[0]["id"]
        
        response = requests.get(
            f"{BASE_URL}/api/dashboard/stats?hospital_id={hospital_id}",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        assert response.status_code == 200, f"Filtered stats failed: {response.text}"


class TestPatients:
    """Test patient CRUD operations"""
    
    def test_create_patient(self, auth_token_with_hospital):
        """Test creating a new patient"""
        token, hospital_id = auth_token_with_hospital
        
        patient_data = {
            "full_name": "TEST_Patient_MDT_001",
            "mrn": "TEST_MRN_001",
            "hospital_id": hospital_id,
            "status": "Active",
            "eligibility_status": "Pending MDT",
            "diagnosis": "COPD Test",
            "demographics": {
                "age": 55,
                "gender": "Male"
            }
        }
        
        response = requests.post(f"{BASE_URL}/api/patients", json=patient_data, headers={
            "Authorization": f"Bearer {token}"
        })
        
        assert response.status_code == 200, f"Create patient failed: {response.text}"
        data = response.json()
        
        # Verify response data
        assert data["full_name"] == patient_data["full_name"]
        assert data["mrn"] == patient_data["mrn"]
        assert data["hospital_id"] == hospital_id
        assert data["eligibility_status"] == "Pending MDT"
        assert "id" in data
        
        return data
    
    def test_get_patients(self, auth_token):
        """Test getting list of patients"""
        response = requests.get(f"{BASE_URL}/api/patients", headers={
            "Authorization": f"Bearer {auth_token}"
        })
        
        assert response.status_code == 200, f"Get patients failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_patients_filtered_by_hospital(self, auth_token_with_hospital):
        """Test getting patients filtered by hospital"""
        token, hospital_id = auth_token_with_hospital
        
        response = requests.get(
            f"{BASE_URL}/api/patients?hospital_id={hospital_id}",
            headers={"Authorization": f"Bearer {token}"}
        )
        
        assert response.status_code == 200, f"Get filtered patients failed: {response.text}"
        data = response.json()
        
        # All returned patients should be from the specified hospital
        for patient in data:
            assert patient.get("hospital_id") == hospital_id, f"Patient from wrong hospital"


class TestTeamNotes:
    """Test team notes functionality"""
    
    def test_create_team_note(self, auth_token_with_hospital, test_patient):
        """Test creating a team note for a patient"""
        token, hospital_id = auth_token_with_hospital
        
        note_data = {
            "patient_id": test_patient["id"],
            "note_text": "TEST_Note: Initial assessment completed."
        }
        
        response = requests.post(f"{BASE_URL}/api/team-notes", json=note_data, headers={
            "Authorization": f"Bearer {token}"
        })
        
        assert response.status_code == 200, f"Create note failed: {response.text}"
        data = response.json()
        
        # Verify note fields
        assert data["note_text"] == note_data["note_text"]
        assert "author_name" in data
        assert "discipline" in data  # Should be auto-filled based on user role
        assert data["discipline"] == "Medical"  # Admin maps to Medical discipline
        
        return data
    
    def test_get_patient_notes(self, auth_token, test_patient):
        """Test getting notes for a patient"""
        response = requests.get(
            f"{BASE_URL}/api/team-notes/patient/{test_patient['id']}",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        assert response.status_code == 200, f"Get notes failed: {response.text}"
        data = response.json()
        
        assert "all_notes" in data
        assert "grouped_by_discipline" in data


class TestMDTMeetings:
    """Test MDT meeting functionality"""
    
    def test_create_mdt_meeting(self, auth_token_with_hospital, test_patient):
        """Test creating an MDT meeting"""
        token, hospital_id = auth_token_with_hospital
        
        meeting_data = {
            "patient_id": test_patient["id"],
            "hospital_id": hospital_id,
            "meeting_date": "2026-02-20",
            "attendee_ids": []
        }
        
        response = requests.post(f"{BASE_URL}/api/mdt-meetings", json=meeting_data, headers={
            "Authorization": f"Bearer {token}"
        })
        
        assert response.status_code == 200, f"Create meeting failed: {response.text}"
        data = response.json()
        
        # Verify meeting data
        assert data["patient_id"] == test_patient["id"]
        assert data["hospital_id"] == hospital_id
        assert data["status"] == "Scheduled"
        assert data["final_decision"] is None
        assert "id" in data
        
        return data
    
    def test_get_mdt_meetings(self, auth_token):
        """Test getting list of MDT meetings"""
        response = requests.get(f"{BASE_URL}/api/mdt-meetings", headers={
            "Authorization": f"Bearer {auth_token}"
        })
        
        assert response.status_code == 200, f"Get meetings failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)


class TestAuditLogs:
    """Test audit logging"""
    
    def test_get_audit_logs(self, auth_token):
        """Test getting audit logs"""
        response = requests.get(f"{BASE_URL}/api/audit-logs", headers={
            "Authorization": f"Bearer {auth_token}"
        })
        
        assert response.status_code == 200, f"Get audit logs failed: {response.text}"
        data = response.json()
        assert isinstance(data, list)


class TestRootEndpoint:
    """Test root API endpoint"""
    
    def test_root_endpoint(self):
        """Test root API info endpoint"""
        response = requests.get(f"{BASE_URL}/api/")
        
        assert response.status_code == 200, f"Root endpoint failed: {response.text}"
        data = response.json()
        
        assert "message" in data
        assert "version" in data
        assert "features" in data


# ============= FIXTURES =============

@pytest.fixture
def auth_token():
    """Get authentication token for tests"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "username": "dr.saleh",
        "password": "Dr.Saleh"
    })
    if response.status_code != 200:
        pytest.skip(f"Authentication failed: {response.text}")
    
    return response.json()["access_token"]


@pytest.fixture
def auth_token_with_hospital(auth_token):
    """Get auth token and select a hospital"""
    # Get first hospital
    hospitals = requests.get(f"{BASE_URL}/api/hospitals").json()
    hospital_id = hospitals[0]["id"]
    
    # Select hospital
    requests.post(
        f"{BASE_URL}/api/auth/select-hospital?hospital_id={hospital_id}",
        headers={"Authorization": f"Bearer {auth_token}"}
    )
    
    return auth_token, hospital_id


@pytest.fixture
def test_patient(auth_token_with_hospital):
    """Create a test patient for use in other tests"""
    token, hospital_id = auth_token_with_hospital
    
    patient_data = {
        "full_name": "TEST_Patient_Fixture",
        "mrn": f"TEST_MRN_FIX_{os.urandom(4).hex()}",
        "hospital_id": hospital_id,
        "status": "Active",
        "eligibility_status": "Pending MDT"
    }
    
    response = requests.post(f"{BASE_URL}/api/patients", json=patient_data, headers={
        "Authorization": f"Bearer {token}"
    })
    
    if response.status_code != 200:
        pytest.skip(f"Could not create test patient: {response.text}")
    
    patient = response.json()
    yield patient
    
    # Cleanup: Delete test patient
    requests.delete(f"{BASE_URL}/api/patients/{patient['id']}", headers={
        "Authorization": f"Bearer {token}"
    })
