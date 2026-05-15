import nextcord
import os
import tempfile
import requests
import mimetypes

IMGUR_CLIENT_ID = 'ad60d2dd234fdea'
IMGUR_CLIENT_SECRET = '9c5340fd6046162d9b8b951669a783c1416da396'
IMGUR_ACCESS_TOKEN = '6d005c9390ac57cc1697c9e853f55999a284bbea'


def upload_to_imgur(file_path):
    headers = {
        "Authorization": f"Bearer {IMGUR_ACCESS_TOKEN}"
    }
    url = "https://api.imgur.com/3/upload"

    mime_type, _ = mimetypes.guess_type(file_path)
    print(f"Uploading file: {file_path} with MIME type: {mime_type}")

    with open(file_path, 'rb') as file:
        files = {'image': (file_path, file, mime_type)}
        response = requests.post(url, headers=headers, files=files)

        print(f"Response Status Code: {response.status_code}")
        print(f"Response Text: {response.text}")

        if response.status_code == 200:
            return response.json()['data']['link']
        else:
            raise Exception(f"Failed to upload image to Imgur: {response.status_code} {response.text}")

# Test function to verify Imgur upload
def test_imgur_upload():
    test_image_path = r"C:\Python\a48B3z3.png"
    try:
        imgur_url = upload_to_imgur(test_image_path)
        print(f"Image uploaded successfully: {imgur_url}")
    except Exception as e:
        print(f"Error: {e}")

# Call the test function
test_imgur_upload()