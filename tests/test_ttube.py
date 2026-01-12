import pytest
import requests

# Define API endpoints
VIDEO_CATALOG_URL = "http://localhost:5001/videos"
UPLOAD_VIDEO_URL = "http://localhost:5003/add-video"
USER_AUTH_REGISTER_URL = "http://localhost:5004/register"
USER_AUTH_LOGIN_URL = "http://localhost:5004/login"
COMMENT_SERVICE_URL = "http://localhost:5005/comments"

### UNIT TESTS ###

def test_video_catalog_service():
    """Test if video catalog service is running and returns videos."""
    response = requests.get(VIDEO_CATALOG_URL)
    assert response.status_code == 200
    assert "videos" in response.json()

def test_user_auth_service():
    """Test user registration and login."""
    test_user = {"username": "testuser", "password": "testpass"}
    
    # Register User
    reg_response = requests.post(USER_AUTH_REGISTER_URL, json=test_user)
    assert reg_response.status_code in [200, 400]  # User might already exist

    # Login User
    login_response = requests.post(USER_AUTH_LOGIN_URL, json=test_user)
    assert login_response.status_code == 200
    assert "token" in login_response.json()  # Token should be returned

def test_upload_video():
    """Test video upload service."""
    video_metadata = {
        "username": "testuser",
        "title": "Test Video",
        "description": "This is a test video",
        "video_url": "http://localhost:8080/videos/test_video.mp4"
    }

    response = requests.post(UPLOAD_VIDEO_URL, json=video_metadata)
    assert response.status_code == 200 or response.status_code == 201

def test_comment_service():
    """Test adding a comment to a video."""
    comment_data = {
        "username": "testuser",
        "comment": "Great video!",
        "video_title": "Test Video"
    }

    response = requests.post(COMMENT_SERVICE_URL, json=comment_data)
    assert response.status_code == 200 or response.status_code == 201

### UI / INTEGRATION TESTS ###

def test_homepage():
    """Test if the homepage loads successfully."""
    response = requests.get("http://localhost:5002/videos")
    assert response.status_code == 200
    assert "<title>Browse Videos</title>" in response.text  # Check if correct page loads

def test_video_page():
    """Test if a video page loads properly."""
    response = requests.get("http://localhost:5002/videos/1")
    assert response.status_code == 200
    assert "video" in response.text  # The page should contain a video element

def test_login_page():
    """Test if the login page is accessible."""
    response = requests.get("http://localhost:5004/login")
    assert response.status_code == 200
    assert "<title>Login</title>" in response.text  # Ensure correct page loads

def test_upload_page():
    """Test if the upload video page is accessible."""
    response = requests.get("http://localhost:5003/upload")
    assert response.status_code == 200
    assert "<title>Upload a Video</title>" in response.text  # Page title should match

if __name__ == "__main__":
    pytest.main()
