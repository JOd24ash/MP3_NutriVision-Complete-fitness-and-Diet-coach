# NutriVision Deployment Checklist

## ✅ Completed Actions

### 1. Security & Configuration
- [x] `.env` file properly configured with production credentials
- [x] PostgreSQL (Neon) configured and active
- [x] JWT_SECRET_KEY set (needs rotation before production)
- [x] GROQ_API_KEY configured
- [x] YOLO checkpoint exists at `backend/checkpoints/best.pt`
- [x] `.gitignore` properly excludes sensitive files

### 2. Build & Dependencies
- [x] Frontend builds successfully (`npm run build`)
- [x] Backend requirements.txt includes all dependencies
- [x] Dockerfile exists for containerization

## ⚠️ Issues to Resolve Before Deployment

### CRITICAL - Security Issues

1. **JWT Secret Key Exposure**
   - **Issue**: Current `.env` has a weak JWT secret key
   - **Action**: Generate a strong, unique secret before deploying
   - **Command**: `python -c "import secrets; print(secrets.token_urlsafe(64))"`

2. **API Keys in .env File**
   - **Issue**: `.env` contains actual API keys and should never be committed
   - **Action**: Ensure `.env` is in `.gitignore` (✓ already done)
   - **Action**: Use environment variables in production platform (Heroku/Vercel/Railway)

3. **CORS Origins Configuration**
   - **Issue**: Currently allows localhost only
   - **Action**: Update `CORS_ORIGINS` in production `.env` with actual domain
   - **Example**: `CORS_ORIGINS=https://nutrivision.com,https://www.nutrivision.com`

### HIGH PRIORITY - Configuration Issues

4. **Environment Variable**
   - **Issue**: `ENV=development` in current `.env`
   - **Action**: Set `ENV=production` for production deployment

5. **Database Connection Pooling**
   - **Issue**: Neon PostgreSQL URL uses pooler, good ✓
   - **Verify**: Connection works in production environment
   - **Action**: Test connection before deployment

6. **Frontend API Proxy**
   - **Issue**: `vite.config.js` hardcodes `http://127.0.0.1:8000`
   - **Action**: This is dev-only; production uses environment variables ✓
   - **Production**: Frontend will call `/api` directly (served by backend or reverse proxy)

7. **Static File Serving**
   - **Issue**: Backend serves uploaded images from local `uploads/` directory
   - **Concern**: Files will be lost on container restart in ephemeral filesystems
   - **Action**: Migrate to cloud storage (AWS S3, Cloudinary, or similar)
   - **Alternative**: Use persistent volume if deploying with Docker

### MEDIUM PRIORITY - Production Optimization

8. **Database Migrations**
   - **Issue**: No Alembic migrations configured
   - **Current**: Uses `Base.metadata.create_all()` on startup
   - **Risk**: Schema changes could break production database
   - **Action**: Set up Alembic for production schema management

9. **Health Check Endpoint**
   - **Missing**: No `/health` or `/ping` endpoint
   - **Action**: Add health check for monitoring and load balancers

10. **Logging Configuration**
    - **Issue**: No structured logging setup
    - **Action**: Configure proper logging for production debugging

11. **Error Handling**
    - **Review**: Ensure all endpoints have proper error handling
    - **Action**: Add global exception handler for FastAPI

12. **Rate Limiting**
    - **Missing**: No rate limiting on API endpoints
    - **Risk**: API abuse and cost overruns (Groq API)
    - **Action**: Add rate limiting middleware

13. **RAG Embedding Model**
    - **Current**: Uses hashing function (not semantic search)
    - **Configured**: `EMBEDDING_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
    - **Issue**: Need to set `RAG_EMBEDDING_BACKEND=sentence_transformer` to use real model
    - **Action**: Test embeddings before deployment

### LOW PRIORITY - Nice to Have

14. **Docker Optimization**
    - **Current**: Single-stage Dockerfile
    - **Action**: Use multi-stage build to reduce image size

15. **Frontend Environment Variables**
    - **Review**: Check if any environment variables needed at build time
    - **Action**: Create `.env.production` for frontend if needed

16. **API Documentation**
    - **Status**: FastAPI auto-generates docs at `/docs`
    - **Action**: Verify docs are accessible in production

17. **Monitoring & Analytics**
    - **Missing**: No application monitoring
    - **Recommendation**: Add Sentry or similar for error tracking

18. **Performance Testing**
    - **Action**: Load test the application before launch
    - **Tools**: k6, Locust, or Apache JMeter

## 📋 Deployment Steps

### For Railway/Render/Fly.io (Recommended)

1. **Create a new project** on your chosen platform
2. **Connect your GitHub repository**
3. **Configure environment variables**:
   ```
   ENV=production
   DATABASE_URL=postgresql+psycopg2://user:password@host:port/database?sslmode=require
   JWT_SECRET_KEY=<generate-new-secure-key>
   CORS_ORIGINS=https://your-domain.com
   GROQ_API_KEY=<your-groq-api-key>
   YOLO_CHECKPOINT_PATH=checkpoints/best.pt
   YOLO_CONFIDENCE=0.25
   YOLO_IMAGE_SIZE=640
   YOLO_DEVICE=cpu
   WHISPER_MODEL=base
   USE_MOCK_DETECTOR=false
   USE_MOCK_TRANSCRIBER=false
   NUTRIVISION_LLM_MODEL=llama-3.3-70b-versatile
   LLM_PROVIDER=groq
   RAG_MAX_DISTANCE=1.2
   EMBEDDING_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
   RAG_EMBEDDING_BACKEND=sentence_transformer
   ```

4. **Backend Deployment**:
   - Set build command: `pip install -r requirements.txt`
   - Set start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Ensure `checkpoints/best.pt` is included (or upload separately)

5. **Frontend Deployment**:
   - Set build command: `cd frontend && npm install && npm run build`
   - Set output directory: `frontend/dist`
   - Add environment variable: `VITE_API_URL=https://your-backend-url.com`

6. **Domain Setup**:
   - Configure custom domain
   - Set up SSL/TLS (usually automatic)
   - Update CORS_ORIGINS with final domain

### For Docker Deployment

1. **Build Docker Image**:
   ```bash
   cd backend
   docker build -t nutrivision-backend .
   ```

2. **Run Container**:
   ```bash
   docker run -p 8000:8000 --env-file .env nutrivision-backend
   ```

3. **Use Docker Compose** (recommended for multi-service setup)

### For Vercel (Frontend Only)

1. **Deploy Frontend**:
   - Connect GitHub repository
   - Set root directory: `frontend`
   - Build command: `npm run build`
   - Output directory: `dist`
   - Add environment variables if needed

2. **Backend** must be deployed separately (Railway/Render/Fly.io)

## 🧪 Pre-Deployment Testing

- [ ] Test all API endpoints with production-like data
- [ ] Verify image upload and processing works
- [ ] Test voice logging with actual audio
- [ ] Verify RAG/chat functionality
- [ ] Test user authentication flow
- [ ] Check database connection and queries
- [ ] Verify CORS settings with production domain
- [ ] Test mobile responsiveness

## 📊 Post-Deployment Verification

- [ ] Health check endpoint responds
- [ ] API documentation accessible at `/docs`
- [ ] User signup/login works
- [ ] Image upload and meal logging works
- [ ] Voice logging functions correctly
- [ ] Chat/RAG provides relevant responses
- [ ] Database persistence verified
- [ ] SSL certificate active
- [ ] Error tracking configured

## 🔒 Security Hardening (Before Production)

- [ ] Rotate all API keys
- [ ] Generate new JWT secret
- [ ] Review and restrict CORS origins
- [ ] Enable HTTPS only
- [ ] Add rate limiting
- [ ] Review and sanitize all user inputs
- [ ] Set up backup strategy for database
- [ ] Configure secrets management (not in .env file)

## 📝 Notes

- **Checkpoint File**: The YOLO model `checkpoints/best.pt` is 6MB+ and must be included in deployment
- **Uploads Directory**: Consider cloud storage for production scalability
- **ChromaDB**: Currently uses local directory; may need persistent volume
- **Whisper Model**: Downloads on first use; ensure sufficient disk space
- **Groq API**: Monitor usage to avoid unexpected costs

## ✅ Ready for Deployment When:

1. All CRITICAL issues resolved
2. Environment variables properly configured
3. Database connection tested
4. Frontend builds without errors
5. All endpoints tested in staging environment
6. Monitoring and logging configured
7. Backup strategy in place
