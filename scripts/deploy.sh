#!/bin/bash
# Deployment script for NutriVision
# Usage: ./scripts/deploy.sh [environment]
# Example: ./scripts/deploy.sh production

set -e  # Exit on any error

ENVIRONMENT=${1:-staging}
echo "🚀 Deploying NutriVision to $ENVIRONMENT..."

# Validation
if [ "$ENVIRONMENT" = "production" ]; then
    echo "⚠️  Production deployment requires confirmation."
    echo "Have you:"
    echo "  1. Updated environment variables?"
    echo "  2. Generated a new JWT_SECRET_KEY?"
    echo "  3. Tested in staging?"
    echo "  4. Created database backups?"
    read -p "Continue? (yes/no): " CONFIRM
    if [ "$CONFIRM" != "yes" ]; then
        echo "❌ Deployment cancelled."
        exit 1
    fi
fi

# Check required files
echo "📋 Checking required files..."
if [ ! -f "backend/.env.$ENVIRONMENT" ]; then
    echo "❌ backend/.env.$ENVIRONMENT not found!"
    exit 1
fi

if [ ! -f "backend/checkpoints/best.pt" ]; then
    echo "⚠️  Warning: YOLO checkpoint not found at backend/checkpoints/best.pt"
    read -p "Continue anyway? (yes/no): " CONFIRM
    if [ "$CONFIRM" != "yes" ]; then
        exit 1
    fi
fi

# Build frontend
echo "🏗️  Building frontend..."
cd frontend
npm ci
npm run build
cd ..

# Build Docker images
echo "🐳 Building Docker images..."
docker-compose -f docker-compose.yml build

# Run database migrations (if using Alembic in future)
# echo "📊 Running database migrations..."
# docker-compose run backend alembic upgrade head

# Health check
echo "🏥 Running health checks..."
docker-compose up -d
sleep 10

# Check if services are healthy
if curl -f http://localhost:8000/health > /dev/null 2>&1; then
    echo "✅ Backend health check passed"
else
    echo "❌ Backend health check failed"
    docker-compose logs backend
    exit 1
fi

if curl -f http://localhost:5173 > /dev/null 2>&1; then
    echo "✅ Frontend health check passed"
else
    echo "❌ Frontend health check failed"
    docker-compose logs frontend
    exit 1
fi

echo "✅ Deployment successful!"
echo "Backend: http://localhost:8000"
echo "Frontend: http://localhost:5173"
echo "API Docs: http://localhost:8000/docs"
echo "Health: http://localhost:8000/health"
