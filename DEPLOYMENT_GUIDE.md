# NutriVision Deployment Guide

## 🚀 Quick Start Deployment Options

### Option 1: Railway (Recommended - Easiest)

Railway provides simple deployment with automatic HTTPS, PostgreSQL, and persistent storage.

1. **Install Railway CLI** (optional):
   ```bash
   npm install -g @railway/cli
   ```

2. **Deploy Backend**:
   - Visit [Railway.app](https://railway.app)
   - Click "New Project" → "Deploy from GitHub repo"
   - Select your repository
   - Railway will auto-detect the Dockerfile
   - Add environment variables (see section below)
   - Deploy!

3. **Deploy Frontend**:
   - Create another Railway service in the same project
   - Point to `frontend/` directory
   - Set build command: `npm ci && npm run build`
   - Set start command: `npx serve -s dist -p $PORT`

4. **Add PostgreSQL** (or use existing Neon):
   - Click "New" → "Database" → "Add PostgreSQL"
   - Railway will auto-inject `DATABASE_URL`

### Option 2: Vercel (Frontend) + Railway/Render (Backend)

**Frontend on Vercel:**
1. Visit [vercel.com](https://vercel.com)
2. Import your GitHub repository
3. Set root directory: `frontend`
4. Framework preset: Vite
5. Add environment variable: `VITE_API_URL=https://your-backend.railway.app`
6. Deploy

**Backend on Railway/Render:**
- Follow Railway steps above, or use Render configuration provided

### Option 3: Docker Compose (Self-Hosted)

```bash
# 1. Update environment variables
cp backend/.env.example backend/.env.production
# Edit .env.production with your values

# 2. Build and start services
docker-compose up -d

# 3. Check health
curl http://localhost:8000/health
curl http://localhost:5173
```

### Option 4: Heroku

```bash
# 1. Install Heroku CLI
# https://devcenter.heroku.com/articles/heroku-cli

# 2. Create apps
heroku create nutrivision-backend
heroku create nutrivision-frontend

# 3. Add PostgreSQL
heroku addons:create heroku-postgresql:mini -a nutrivision-backend

# 4. Set environment variables
heroku config:set ENV=production -a nutrivision-backend
heroku config:set JWT_SECRET_KEY=your-secret-key -a nutrivision-backend
# ... (see environment variables section)

# 5. Deploy backend
cd backend
git push heroku main

# 6. Deploy frontend
cd ../frontend
git push heroku main
```

## 🔐 Environment Variables Configuration

### Critical Variables (Must Change for Production)

```bash
# Generate a new JWT secret:
python scripts/generate-secrets.py

# Or manually:
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

### Backend Environment Variables

Create these in your deployment platform:

```bash
# Application
ENV=production
JWT_SECRET_KEY=<generated-secure-key>

# Database
DATABASE_URL=postgresql+psycopg2://user:password@host:port/database?sslmode=require

# CORS (replace with your actual domain)
CORS_ORIGINS=https://nutrivision.com,https://www.nutrivision.com

# YOLO Model
YOLO_CHECKPOINT_PATH=checkpoints/best.pt
YOLO_CONFIDENCE=0.25
YOLO_IMAGE_SIZE=640
YOLO_DEVICE=cpu
USE_MOCK_DETECTOR=false

# Speech Recognition
WHISPER_MODEL=base
USE_MOCK_TRANSCRIBER=false

# AI Chat (Groq)
LLM_PROVIDER=groq
NUTRIVISION_LLM_MODEL=llama-3.3-70b-versatile
GROQ_API_KEY=<your-groq-api-key>
RAG_MAX_DISTANCE=1.2

# Embeddings (use sentence_transformer for production)
RAG_EMBEDDING_BACKEND=sentence_transformer
EMBEDDING_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
```

### Frontend Environment Variables

```bash
VITE_API_URL=https://your-backend-url.com
```

## 📋 Pre-Deployment Checklist

### Security
- [ ] Generate new JWT_SECRET_KEY (never use default)
- [ ] Rotate all API keys
- [ ] Update CORS_ORIGINS with actual domain
- [ ] Verify .env is in .gitignore (should not be committed)
- [ ] Set ENV=production

### Files & Dependencies
- [ ] Ensure checkpoints/best.pt exists (or upload separately)
- [ ] Run `npm install` and `npm run build` to test frontend
- [ ] Run `pip install -r requirements.txt` to test backend
- [ ] Verify all environment variables are set

### Database
- [ ] Database URL is correct and accessible
- [ ] Database user has proper permissions
- [ ] SSL mode is enabled for PostgreSQL

### Testing
- [ ] Test health endpoint: `curl https://your-backend/health`
- [ ] Test API docs: `https://your-backend/docs`
- [ ] Test authentication (signup/login)
- [ ] Test meal logging (photo, voice, manual)
- [ ] Test chat functionality

## 🔧 Platform-Specific Instructions

### Railway

**Backend:**
1. Create new project from GitHub
2. Add PostgreSQL database (or link Neon)
3. Set environment variables in dashboard
4. Railway auto-detects Dockerfile
5. Deploy automatically on git push

**Persistent Storage for Uploads:**
```bash
# In Railway dashboard:
# Add volume: /app/uploads
# Add volume: /app/chroma_data
```

### Render

1. Connect GitHub repository
2. Use provided `render.yaml` for automatic setup
3. Or manually:
   - Create Web Service
   - Build Command: `pip install -r backend/requirements.txt`
   - Start Command: `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Add environment variables

### Vercel (Frontend Only)

1. Import from GitHub
2. Set framework preset to "Vite"
3. Set root directory to `frontend`
4. Build command: `npm run build`
5. Output directory: `dist`
6. Add environment variables

### Fly.io

```bash
# Install Fly CLI
curl -L https://fly.io/install.sh | sh

# Launch app
fly launch

# Set secrets
fly secrets set JWT_SECRET_KEY=your-secret
fly secrets set GROQ_API_KEY=your-key
fly secrets set DATABASE_URL=your-db-url

# Deploy
fly deploy
```

## 📊 Post-Deployment Verification

```bash
# 1. Check health
curl https://your-backend.com/health

# 2. Check API docs
open https://your-backend.com/docs

# 3. Test authentication
curl -X POST https://your-backend.com/api/v1/auth/signup \
  -H "Content-Type: application/json" \
  -d '{"name":"Test","email":"test@example.com","password":"Test123!"}'

# 4. Check vision status
curl https://your-backend.com/api/v1/vision/status

# 5. Monitor logs
# Railway: View in dashboard
# Render: View in dashboard
# Heroku: heroku logs --tail -a your-app-name
```

## 🐛 Troubleshooting

### "Module not found" errors
- Ensure all dependencies in requirements.txt are installed
- Check Python version (3.11+ required)

### "YOLO checkpoint not found"
- Upload checkpoints/best.pt to deployment
- Verify YOLO_CHECKPOINT_PATH is correct
- For Railway/Render: Use persistent volume

### "Database connection failed"
- Verify DATABASE_URL is correct
- Check SSL mode (required for most cloud databases)
- Ensure database user has proper permissions

### "CORS errors" in browser
- Update CORS_ORIGINS with your frontend domain
- Include both www and non-www versions if applicable
- Restart backend after changing CORS settings

### "Groq API errors"
- Verify GROQ_API_KEY is set correctly
- Check API quota/limits
- Monitor Groq dashboard for usage

### Upload failures
- For Railway/Render: Set up persistent volumes
- For production: Consider migrating to S3/Cloudinary

## 🔄 Continuous Deployment

### GitHub Actions (Example)

Create `.github/workflows/deploy.yml`:

```yaml
name: Deploy

on:
  push:
    branches: [main]

jobs:
  deploy-backend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Deploy to Railway
        run: |
          npm install -g @railway/cli
          railway up --service backend
        env:
          RAILWAY_TOKEN: ${{ secrets.RAILWAY_TOKEN }}

  deploy-frontend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Deploy to Vercel
        run: npx vercel --prod --token=${{ secrets.VERCEL_TOKEN }}
```

## 📈 Monitoring & Maintenance

### Health Checks
- Set up monitoring (UptimeRobot, Pingdom)
- Monitor `/health` endpoint every 5 minutes
- Set up alerts for downtime

### Error Tracking
Consider adding Sentry:
```bash
pip install sentry-sdk
```

### Logging
- Railway/Render provide built-in logging
- For advanced needs: Papertrail, Loggly, or ELK stack

### Database Backups
- Enable automatic backups on your database provider
- Test restore procedure
- Keep at least 7 days of backups

### Cost Monitoring
- Monitor Groq API usage
- Track database storage growth
- Set up billing alerts

## 🎯 Performance Optimization

1. **Enable Compression**: GZIP enabled in nginx config ✓
2. **CDN**: Use Vercel Edge Network or Cloudflare
3. **Image Optimization**: Consider Cloudinary for uploads
4. **Database**: Add indexes for frequently queried fields
5. **Caching**: Add Redis for session storage (future)

## 🔒 Security Best Practices

1. **Secrets Management**:
   - Never commit .env files
   - Use platform secret managers
   - Rotate keys regularly

2. **HTTPS Only**:
   - Most platforms provide auto-SSL
   - Redirect HTTP to HTTPS

3. **Rate Limiting**:
   - Implemented in middleware ✓
   - Consider upgrading to Redis-based for production

4. **Input Validation**:
   - Pydantic models handle this ✓
   - Review before launch

5. **Database Security**:
   - Use connection pooling
   - Enable SSL mode
   - Restrict access by IP if possible

## 📞 Support & Resources

- [Railway Docs](https://docs.railway.app/)
- [Render Docs](https://render.com/docs)
- [Vercel Docs](https://vercel.com/docs)
- [FastAPI Docs](https://fastapi.tiangolo.com/)
- [Vite Docs](https://vitejs.dev/)

## ✅ Deployment Complete!

Once deployed:
1. Update README with live URLs
2. Share with beta testers
3. Monitor logs for first 24 hours
4. Set up continuous monitoring
5. Plan for scaling as needed

Good luck! 🚀
