"""
backend/config.py
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # Flask
    SECRET_KEY = os.getenv('SECRET_KEY', 'smartcrop-secret-key-2024')
    FLASK_ENV  = os.getenv('FLASK_ENV', 'development')
    DEBUG      = os.getenv('FLASK_DEBUG', 'True') == 'True'

    # Firebase
    FIREBASE_CREDENTIALS = os.getenv('FIREBASE_CREDENTIALS', 'firebase_config.json')

    # File upload
    ALLOWED_EXTENSIONS   = {'csv', 'png', 'jpg', 'jpeg', 'tif', 'tiff'}
    MAX_CONTENT_LENGTH   = 16 * 1024 * 1024          # 16 MB
    UPLOAD_FOLDER        = 'uploads'

    # ML thresholds
    SOIL_MOISTURE_THRESHOLD        = 35
    TEMPERATURE_OPTIMAL_MIN        = 25
    TEMPERATURE_OPTIMAL_MAX        = 35
    HUMIDITY_PEST_RISK_THRESHOLD   = 70
    NDVI_HEALTHY_THRESHOLD         = 0.6
    NDVI_MODERATE_THRESHOLD        = 0.4

    # Rate limiting
    RATELIMIT_STORAGE_URL = "memory://"