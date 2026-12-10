#!/usr/bin/env python3
"""
Generate secure secrets for production deployment.
Usage: python scripts/generate-secrets.py
"""

import secrets
import base64

def generate_jwt_secret(length=64):
    """Generate a secure JWT secret key."""
    return secrets.token_urlsafe(length)

def generate_api_key(length=32):
    """Generate a secure API key."""
    return secrets.token_hex(length)

def generate_database_password(length=32):
    """Generate a secure database password."""
    # Use only alphanumeric characters for database compatibility
    alphabet = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
    return ''.join(secrets.choice(alphabet) for _ in range(length))

if __name__ == "__main__":
    print("=" * 70)
    print("NutriVision - Secure Secrets Generator")
    print("=" * 70)
    print("\n⚠️  IMPORTANT: Store these securely and never commit to version control!\n")
    
    print("1. JWT Secret Key (use for JWT_SECRET_KEY):")
    print(f"   {generate_jwt_secret()}")
    print()
    
    print("2. Alternative JWT Secret Key (backup):")
    print(f"   {generate_jwt_secret()}")
    print()
    
    print("3. Database Password (if creating new database):")
    print(f"   {generate_database_password()}")
    print()
    
    print("4. API Key (for future use/webhooks):")
    print(f"   {generate_api_key()}")
    print()
    
    print("=" * 70)
    print("Next steps:")
    print("1. Copy the JWT Secret Key to your .env.production file")
    print("2. Store secrets in your deployment platform's secret manager")
    print("3. Never share these values or commit them to Git")
    print("=" * 70)
