"""
backend/train_models.py
Run this once to train and persist all ML models before starting the server.

Usage:  python train_models.py
"""
import os
import sys

# Make sure the backend root is on the path when running directly
sys.path.insert(0, os.path.dirname(__file__))

from ml_models.irrigation_model  import train_irrigation_model
from ml_models.pest_model         import train_pest_risk_model
from ml_models.crop_health_cnn    import train_crop_health_model

if __name__ == '__main__':
    os.makedirs('trained_models', exist_ok=True)

    print("=" * 60)
    print(" SmartCrop AI — Model Training")
    print("=" * 60)

    print("\n[1/3] Irrigation model …")
    train_irrigation_model()

    print("\n[2/3] Pest risk model …")
    train_pest_risk_model()

    print("\n[3/3] Crop health CNN (architecture only — no image data) …")
    train_crop_health_model()

    print("\n✅  All models trained and saved to trained_models/")