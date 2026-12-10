# 🚀 Deploy NutriVision on Render.com

## ✅ **Prerequisites Checklist**

- [ ] Code pushed to GitHub
- [ ] Render.com account created (free)
- [ ] JWT secret generated (see below)

---

## 🔑 **Step 1: Generate JWT Secret**

```powershell
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

**Copy the output** - you'll add this as `JWT_SECRET_KEY`

---

## 🎯 **Step 2: Deploy Backend**

### Manual Deployment (Easiest):

1. Go to [render.com/dashboard](https://dashboard.render.com/)
2. Click **"New +"** → **"Web Service"**
3. Connect your GitHub repository
4. Configure:

**Basic Settings:**
```
Name: nutrivision-backend
Region: Oregon (US West)
Branch: main
Root Directory: backend
Runtime: Python 3
```

**Build & Start:**
```bash
Build Command: pip install -r requirements.txt
Start Command: uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

**Plan:** Free (or Starter $7/month for no sleep)

5. **Add Environment Variables** (click "Advanced"):

```bash
ENV=production
JWT_SECRET_KEY=YOUR_GENERATED_SECRET_FROM_STEP_1
DATABASE_URL=postgresql+psycopg2://user:password@host:port/database?sslmode=require
CORS_ORIGINS=https://nutrivision-frontend.onrender.com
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
RAG_EMBEDDING_BACKEND=sentence_transformer
EMBEDDING_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
PYTHON_VERSION=3.11.0
```

6. Click **"Create Web Service"**

**Wait 5-10 minutes** for initial build. Render will give you a URL like:
`https://nutrivision-backend.onrender.com`

---

## 🎨 **Step 3: Deploy Frontend**

1. In Render Dashboard → **"New +"** → **"Static Site"**
2. Connect same GitHub repository
3. Configure:

**Basic Settings:**
```
Name: nutrivision-frontend
Branch: main
Root Directory: frontend
```

**Build Settings:**
```bash
Build Command: npm install && npm run build
Publish Directory: dist
```

4. **Add Environment Variable**:

```bash
NODE_VERSION=18
VITE_API_URL=https://nutrivision-backend.onrender.com
```
(Use your actual backend URL from Step 2)

5. Click **"Create Static Site"**

**Wait 3-5 minutes** for build. You'll get a URL like:
`https://nutrivision-frontend.onrender.com`

---

## 🔄 **Step 4: Update CORS (Important!)**

1. Go back to **backend service** settings
2. Click **"Environment"**
3. Edit `CORS_ORIGINS` to include both frontend URLs:

```bash
CORS_ORIGINS=https://nutrivision-frontend.onrender.com,https://nutrivision-backend.onrender.com
```

4. Save → Service will auto-redeploy

---

## ✅ **Step 5: Verify Deployment**

Test these URLs in browser:

```bash
# Backend health check (should show JSON)
https://nutrivision-backend.onrender.com/health

# Backend API docs (should show interactive API)
https://nutrivision-backend.onrender.com/docs

# Frontend (should load your app)
https://nutrivision-frontend.onrender.com
```

---

## 🐛 **Troubleshooting**

### "Service Unavailable" or Build Failed

**Check Render Logs:**
1. Go to your service
2. Click "Logs" tab
3. Look for errors

**Common Fixes:**
- Missing environment variable → Add it in settings
- Python version issue → Add `PYTHON_VERSION=3.11.0`
- Port binding error → Make sure start command uses `$PORT`

### CORS Errors

Update `CORS_ORIGINS` with your actual frontend URL.

### Database Connection Failed

Verify `DATABASE_URL` is correct and includes `?sslmode=require`

### Free Tier Limitations

**Free tier sleeps after 15 minutes of inactivity.**

**Solutions:**
1. Upgrade to Starter plan ($7/month) - no sleep
2. Use a cron job to ping `/health` every 10 minutes
3. Accept 30-second cold start delay

---

## 💰 **Cost**

**Free Tier:**
- Backend: Free (sleeps after 15 min inactivity)
- Frontend: Free (no sleep)
- Database: Using Neon (free tier)
- **Total: $0/month**

**Paid Option:**
- Backend: $7/month (no sleep, better performance)
- Frontend: Free
- **Total: $7/month**

---

## 🔄 **Auto-Deploy**

After initial setup, Render **automatically deploys** when you:
1. Push to GitHub main branch
2. Render detects changes
3. Rebuilds and redeploys automatically

---

## 📊 **Next Steps**

1. ✅ Test all features
2. ✅ Monitor logs for errors
3. ✅ Set up custom domain (optional)
4. ✅ Enable auto-scaling if needed

---

## ⚡ **Quick Deploy Checklist**

- [ ] Generated JWT secret
- [ ] Created backend web service
- [ ] Added all environment variables
- [ ] Backend deployed successfully
- [ ] Created frontend static site
- [ ] Updated CORS_ORIGINS
- [ ] Tested /health endpoint
- [ ] Tested /docs endpoint
- [ ] Tested frontend loads
- [ ] Tested login/signup works

**You're live! 🎉**
