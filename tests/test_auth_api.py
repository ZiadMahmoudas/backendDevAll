"""
Test Authentication API Endpoints
Tests: Register, Login, Hospital Selection, Token Validation
"""
import pytest
import requests
import os
import time
import random
import string

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://patient-assess-app.preview.emergentagent.com').rstrip('/')


def generate_random_string(length=8):
    """Generate a random string for test usernames"""
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=length))


class TestHealthCheck:
    """Basic API health check"""
    
    def test_api_root(self):
        """Test API root endpoint"""
        response = requests.get(f"{BASE_URL}/api/")
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        print(f"API Root: {data}")


class TestHospitals:
    """Hospital list endpoint tests"""
    
    def test_get_hospitals_list(self):
        """Test GET /api/hospitals returns all 19 hospitals"""
        response = requests.get(f"{BASE_URL}/api/hospitals")
        assert response.status_code == 200
        
        hospitals = response.json()
        assert isinstance(hospitals, list)
        assert len(hospitals) == 19, f"Expected 19 hospitals, got {len(hospitals)}"
        
        # Verify structure of hospital objects
        for hospital in hospitals:
            assert "id" in hospital
            assert "name" in hospital
            assert "region" in hospital
        
        print(f"Found {len(hospitals)} hospitals")
    
    def test_hospitals_grouped_by_region(self):
        """Verify hospitals are from different regions"""
        response = requests.get(f"{BASE_URL}/api/hospitals")
        hospitals = response.json()
        
        regions = set(h["region"] for h in hospitals)
        # Should have multiple regions
        assert len(regions) > 5, f"Expected multiple regions, got {len(regions)}"
        
        print(f"Hospitals span {len(regions)} regions: {regions}")


class TestUserRegistration:
    """User registration endpoint tests"""
    
    def test_register_new_user(self):
        """Test POST /api/auth/register creates new user"""
        unique_username = f"TEST_user_{generate_random_string()}"
        
        response = requests.post(
            f"{BASE_URL}/api/auth/register",
            json={
                "username": unique_username,
                "password": "testpass123",
                "full_name": "Test User Registration",
                "email": f"{unique_username}@test.com"
            }
        )
        
        assert response.status_code == 200, f"Registration failed: {response.text}"
        
        data = response.json()
        assert "access_token" in data
        assert "user" in data
        assert data["user"]["username"] == unique_username.lower()
        assert data["user"]["full_name"] == "Test User Registration"
        assert data["user"]["hospital_id"] is None  # No hospital selected yet
        
        print(f"Registered user: {data['user']['username']}")
        return data
    
    def test_register_duplicate_username_fails(self):
        """Test that registering with existing username fails"""
        unique_username = f"TEST_dup_{generate_random_string()}"
        
        # First registration should succeed
        response1 = requests.post(
            f"{BASE_URL}/api/auth/register",
            json={
                "username": unique_username,
                "password": "testpass123",
                "full_name": "First User"
            }
        )
        assert response1.status_code == 200
        
        # Second registration with same username should fail
        response2 = requests.post(
            f"{BASE_URL}/api/auth/register",
            json={
                "username": unique_username,
                "password": "testpass456",
                "full_name": "Second User"
            }
        )
        assert response2.status_code == 400
        data = response2.json()
        assert "already exists" in data.get("detail", "").lower()
        
        print(f"Duplicate username correctly rejected")


class TestUserLogin:
    """User login endpoint tests"""
    
    @pytest.fixture(scope="class")
    def test_user(self):
        """Create a test user for login tests"""
        unique_username = f"TEST_login_{generate_random_string()}"
        
        response = requests.post(
            f"{BASE_URL}/api/auth/register",
            json={
                "username": unique_username,
                "password": "logintest123",
                "full_name": "Test Login User"
            }
        )
        assert response.status_code == 200
        return {"username": unique_username, "password": "logintest123"}
    
    def test_login_success(self, test_user):
        """Test POST /api/auth/login with valid credentials"""
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={
                "username": test_user["username"],
                "password": test_user["password"]
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert "access_token" in data
        assert "user" in data
        assert data["token_type"] == "bearer"
        assert data["user"]["username"] == test_user["username"].lower()
        
        print(f"Login successful for: {data['user']['username']}")
    
    def test_login_invalid_password(self, test_user):
        """Test login with wrong password fails"""
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={
                "username": test_user["username"],
                "password": "wrongpassword"
            }
        )
        
        assert response.status_code == 401
        data = response.json()
        assert "invalid" in data.get("detail", "").lower()
        
        print("Invalid password correctly rejected")
    
    def test_login_nonexistent_user(self):
        """Test login with non-existent user fails"""
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={
                "username": "nonexistent_user_xyz_123",
                "password": "anypassword"
            }
        )
        
        assert response.status_code == 401
        print("Non-existent user correctly rejected")


class TestHospitalSelection:
    """Hospital selection endpoint tests"""
    
    @pytest.fixture(scope="class")
    def authenticated_user(self):
        """Create and login a test user"""
        unique_username = f"TEST_hospital_{generate_random_string()}"
        
        # Register
        response = requests.post(
            f"{BASE_URL}/api/auth/register",
            json={
                "username": unique_username,
                "password": "hospitaltest123",
                "full_name": "Test Hospital User"
            }
        )
        assert response.status_code == 200
        data = response.json()
        return {
            "token": data["access_token"],
            "user_id": data["user"]["id"]
        }
    
    def test_select_hospital_success(self, authenticated_user):
        """Test POST /api/auth/select-hospital with valid hospital"""
        response = requests.post(
            f"{BASE_URL}/api/auth/select-hospital?hospital_id=kfsh_dammam",
            headers={"Authorization": f"Bearer {authenticated_user['token']}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["hospital_id"] == "kfsh_dammam"
        assert "King Fahd Specialist Hospital" in data["hospital_name"]
        
        print(f"Hospital selected: {data['hospital_name']}")
    
    def test_select_invalid_hospital_fails(self, authenticated_user):
        """Test selecting invalid hospital ID fails"""
        response = requests.post(
            f"{BASE_URL}/api/auth/select-hospital?hospital_id=invalid_hospital_xyz",
            headers={"Authorization": f"Bearer {authenticated_user['token']}"}
        )
        
        assert response.status_code == 400
        data = response.json()
        assert "invalid" in data.get("detail", "").lower()
        
        print("Invalid hospital correctly rejected")
    
    def test_select_hospital_without_auth_fails(self):
        """Test selecting hospital without authentication fails"""
        response = requests.post(
            f"{BASE_URL}/api/auth/select-hospital?hospital_id=kfsh_dammam"
        )
        
        assert response.status_code == 401
        print("Unauthenticated request correctly rejected")


class TestAuthMe:
    """Get current user endpoint tests"""
    
    @pytest.fixture(scope="class")
    def user_with_hospital(self):
        """Create user and select hospital"""
        unique_username = f"TEST_me_{generate_random_string()}"
        
        # Register
        response = requests.post(
            f"{BASE_URL}/api/auth/register",
            json={
                "username": unique_username,
                "password": "metest123",
                "full_name": "Test Me User"
            }
        )
        data = response.json()
        token = data["access_token"]
        
        # Select hospital
        requests.post(
            f"{BASE_URL}/api/auth/select-hospital?hospital_id=ksmc_riyadh",
            headers={"Authorization": f"Bearer {token}"}
        )
        
        return {"token": token, "username": unique_username}
    
    def test_get_current_user_info(self, user_with_hospital):
        """Test GET /api/auth/me returns current user info"""
        response = requests.get(
            f"{BASE_URL}/api/auth/me",
            headers={"Authorization": f"Bearer {user_with_hospital['token']}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["username"] == user_with_hospital["username"].lower()
        assert data["full_name"] == "Test Me User"
        assert data["hospital_id"] == "ksmc_riyadh"
        assert "King Saud Medical City" in data["hospital_name"]
        
        print(f"User info: {data['username']} at {data['hospital_name']}")
    
    def test_get_me_without_auth_fails(self):
        """Test GET /api/auth/me without token fails"""
        response = requests.get(f"{BASE_URL}/api/auth/me")
        assert response.status_code == 401
        print("Unauthenticated /me correctly rejected")
    
    def test_get_me_with_invalid_token_fails(self):
        """Test GET /api/auth/me with invalid token fails"""
        response = requests.get(
            f"{BASE_URL}/api/auth/me",
            headers={"Authorization": "Bearer invalid_token_xyz"}
        )
        assert response.status_code == 401
        print("Invalid token correctly rejected")


class TestLogout:
    """Logout endpoint tests"""
    
    def test_logout_endpoint(self):
        """Test POST /api/auth/logout returns success"""
        response = requests.post(f"{BASE_URL}/api/auth/logout")
        
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert "logged out" in data["message"].lower()
        
        print("Logout endpoint working")


class TestFullAuthFlow:
    """Test complete authentication flow"""
    
    def test_full_flow_register_login_hospital_me(self):
        """Test complete flow: Register -> Login -> Select Hospital -> Get User"""
        unique_username = f"TEST_fullflow_{generate_random_string()}"
        
        # Step 1: Register
        register_response = requests.post(
            f"{BASE_URL}/api/auth/register",
            json={
                "username": unique_username,
                "password": "fullflowtest123",
                "full_name": "Full Flow Test User",
                "email": f"{unique_username}@test.com"
            }
        )
        assert register_response.status_code == 200
        register_data = register_response.json()
        assert register_data["user"]["hospital_id"] is None
        print(f"Step 1: Registered user {unique_username}")
        
        # Step 2: Login with same credentials
        login_response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={
                "username": unique_username,
                "password": "fullflowtest123"
            }
        )
        assert login_response.status_code == 200
        login_data = login_response.json()
        token = login_data["access_token"]
        assert login_data["user"]["hospital_id"] is None
        print(f"Step 2: Logged in, got token")
        
        # Step 3: Select hospital
        hospital_response = requests.post(
            f"{BASE_URL}/api/auth/select-hospital?hospital_id=kfmc_riyadh",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert hospital_response.status_code == 200
        hospital_data = hospital_response.json()
        assert hospital_data["hospital_id"] == "kfmc_riyadh"
        print(f"Step 3: Selected hospital {hospital_data['hospital_name']}")
        
        # Step 4: Get current user to verify hospital is saved
        me_response = requests.get(
            f"{BASE_URL}/api/auth/me",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert me_response.status_code == 200
        me_data = me_response.json()
        assert me_data["hospital_id"] == "kfmc_riyadh"
        assert me_data["hospital_name"] == "King Fahad Medical City – Riyadh"
        print(f"Step 4: Verified user has hospital: {me_data['hospital_name']}")
        
        print("FULL AUTH FLOW COMPLETE!")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
