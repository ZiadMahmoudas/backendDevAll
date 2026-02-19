"""
Backend API Tests for Statistics endpoint
Tests the /api/stats endpoint which returns assessment and outcome statistics
including individual_outcomes array for per-patient view
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://patient-assess-app.preview.emergentagent.com')


class TestStatisticsEndpoint:
    """Test the /api/stats endpoint"""
    
    def test_stats_endpoint_returns_200(self):
        """Test that /api/stats returns 200 OK"""
        response = requests.get(f"{BASE_URL}/api/stats")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        print("PASS: /api/stats returns 200 OK")
    
    def test_stats_contains_patient_assessment_data(self):
        """Test that stats response contains patient assessment statistics"""
        response = requests.get(f"{BASE_URL}/api/stats")
        data = response.json()
        
        # Verify patient assessment fields exist
        assert 'total_patients' in data, "Missing 'total_patients' field"
        assert 'eligible_patients' in data, "Missing 'eligible_patients' field"
        assert 'not_eligible' in data, "Missing 'not_eligible' field"
        assert 'high_priority_fast_track' in data, "Missing 'high_priority_fast_track' field"
        assert 'standard_priority' in data, "Missing 'standard_priority' field"
        
        # Verify data types
        assert isinstance(data['total_patients'], int), "total_patients should be int"
        assert isinstance(data['eligible_patients'], int), "eligible_patients should be int"
        
        print(f"PASS: Patient assessment data - Total: {data['total_patients']}, Eligible: {data['eligible_patients']}, Not Eligible: {data['not_eligible']}")
    
    def test_stats_contains_outcome_stats(self):
        """Test that stats response contains outcome_stats object"""
        response = requests.get(f"{BASE_URL}/api/stats")
        data = response.json()
        
        assert 'outcome_stats' in data, "Missing 'outcome_stats' field"
        outcome_stats = data['outcome_stats']
        
        # Verify outcome_stats structure
        assert 'total_outcomes' in outcome_stats, "Missing 'total_outcomes' in outcome_stats"
        assert 'average_score' in outcome_stats, "Missing 'average_score' in outcome_stats"
        assert 'response_distribution' in outcome_stats, "Missing 'response_distribution' in outcome_stats"
        assert 'domain_averages' in outcome_stats, "Missing 'domain_averages' in outcome_stats"
        assert 'measure_improvements' in outcome_stats, "Missing 'measure_improvements' in outcome_stats"
        
        print(f"PASS: Outcome stats - Total: {outcome_stats['total_outcomes']}, Avg Score: {outcome_stats['average_score']}%")
    
    def test_stats_contains_individual_outcomes(self):
        """Test that stats response contains individual_outcomes array for Per Patient view"""
        response = requests.get(f"{BASE_URL}/api/stats")
        data = response.json()
        
        outcome_stats = data.get('outcome_stats', {})
        assert 'individual_outcomes' in outcome_stats, "Missing 'individual_outcomes' in outcome_stats"
        
        individual_outcomes = outcome_stats['individual_outcomes']
        assert isinstance(individual_outcomes, list), "individual_outcomes should be a list"
        
        print(f"PASS: individual_outcomes array exists with {len(individual_outcomes)} entries")
    
    def test_individual_outcomes_structure(self):
        """Test that each individual outcome has required fields"""
        response = requests.get(f"{BASE_URL}/api/stats")
        data = response.json()
        
        individual_outcomes = data.get('outcome_stats', {}).get('individual_outcomes', [])
        
        if len(individual_outcomes) > 0:
            outcome = individual_outcomes[0]
            
            # Required fields for individual patient view
            required_fields = ['id', 'patient_name', 'percentage', 'interpretation', 
                             'total_score', 'max_possible', 'domain_scores', 'measure_changes']
            
            for field in required_fields:
                assert field in outcome, f"Missing '{field}' in individual outcome"
            
            # Verify data types
            assert isinstance(outcome['percentage'], (int, float)), "percentage should be numeric"
            assert isinstance(outcome['domain_scores'], dict), "domain_scores should be dict"
            assert isinstance(outcome['measure_changes'], dict), "measure_changes should be dict"
            
            print(f"PASS: Individual outcome structure verified - Patient: {outcome['patient_name']}, Score: {outcome['percentage']}%")
        else:
            pytest.skip("No individual outcomes to verify structure")
    
    def test_response_distribution_structure(self):
        """Test that response distribution has all required categories"""
        response = requests.get(f"{BASE_URL}/api/stats")
        data = response.json()
        
        response_dist = data.get('outcome_stats', {}).get('response_distribution', {})
        
        expected_categories = ['excellent', 'good', 'moderate', 'mild', 'poor']
        for category in expected_categories:
            assert category in response_dist, f"Missing '{category}' in response_distribution"
            assert isinstance(response_dist[category], int), f"{category} should be int"
        
        print(f"PASS: Response distribution - Excellent: {response_dist['excellent']}, Good: {response_dist['good']}, Moderate: {response_dist['moderate']}")
    
    def test_domain_averages_structure(self):
        """Test that domain averages has expected domains"""
        response = requests.get(f"{BASE_URL}/api/stats")
        data = response.json()
        
        domain_avgs = data.get('outcome_stats', {}).get('domain_averages', {})
        
        expected_domains = ['functional', 'dyspnea', 'quality_of_life', 'psychological', 
                          'muscle_strength', 'clinical', 'oxygenation']
        
        for domain in expected_domains:
            assert domain in domain_avgs, f"Missing '{domain}' in domain_averages"
            assert 'average' in domain_avgs[domain], f"Missing 'average' in {domain}"
        
        print(f"PASS: Domain averages verified for {len(expected_domains)} domains")
    
    def test_measure_improvements_structure(self):
        """Test that measure improvements has key measures"""
        response = requests.get(f"{BASE_URL}/api/stats")
        data = response.json()
        
        measure_impr = data.get('outcome_stats', {}).get('measure_improvements', {})
        
        expected_measures = ['6mwt', 'cat', 'mmrc', 'sgrq']
        for measure in expected_measures:
            assert measure in measure_impr, f"Missing '{measure}' in measure_improvements"
            assert 'improvement_rate' in measure_impr[measure], f"Missing 'improvement_rate' in {measure}"
        
        print(f"PASS: Measure improvements verified for {len(expected_measures)} key measures")


class TestOutcomesEndpoint:
    """Test the /api/outcomes endpoint"""
    
    def test_outcomes_endpoint_returns_200(self):
        """Test that /api/outcomes returns 200 OK"""
        response = requests.get(f"{BASE_URL}/api/outcomes")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        print("PASS: /api/outcomes returns 200 OK")
    
    def test_outcomes_returns_list(self):
        """Test that outcomes endpoint returns a list"""
        response = requests.get(f"{BASE_URL}/api/outcomes")
        data = response.json()
        
        assert isinstance(data, list), "Outcomes should return a list"
        print(f"PASS: /api/outcomes returns list with {len(data)} outcomes")


class TestPatientsEndpoint:
    """Test the /api/patients endpoint"""
    
    def test_patients_endpoint_returns_200(self):
        """Test that /api/patients returns 200 OK"""
        response = requests.get(f"{BASE_URL}/api/patients")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        print("PASS: /api/patients returns 200 OK")
    
    def test_patients_returns_list(self):
        """Test that patients endpoint returns a list"""
        response = requests.get(f"{BASE_URL}/api/patients")
        data = response.json()
        
        assert isinstance(data, list), "Patients should return a list"
        print(f"PASS: /api/patients returns list with {len(data)} patients")


class TestRootEndpoint:
    """Test the root API endpoint"""
    
    def test_root_endpoint_returns_200(self):
        """Test that /api/ returns 200 OK"""
        response = requests.get(f"{BASE_URL}/api/")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        print("PASS: /api/ root returns 200 OK")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
