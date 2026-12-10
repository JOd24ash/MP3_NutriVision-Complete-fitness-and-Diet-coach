# 🚀 Deploy NutriVision RIGHT NOW (Render.com)

## ⚡ **5-Minute Deployment**

### **Step 1: Get Your Secret (30 seconds)**

Open PowerShell and run:
```powershell
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

**Copy the long string it gives you** ← This is your JWT secret

---

### **Step 2: Push to GitHub (1 minute)**

```bash
git add .
git commit -m "Ready for Render deployment"
git push origin main
```

---

### **Step 3: Deploy Backend (2 minutes)**

1. Go to **[render.com](https://render.com)** → Sign in with GitHub

2. Click **"New +"** → **"Web Service"**

3. Select your **NutriVision repository**

4. Fill in these fields **EXACTLY**:

   | Field | Value |
   |-------|-------|
   | Name | `nutrivision-backend` |
   | Root Directory | `backend` |
   | Runtime | `Python 3` |
   | Build Command | `pip install -r requirements.txt` |
   | Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
   | Plan | **Free** |

5. Click **"Advanced"** → Add these **Environment Variables**:

   **Copy-paste this entire block:**
   ```
   ENV=production
   JWT_SECRET_KEY=PASTE_YOUR_SECRET_FROM_STEP_1_HERE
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

**Wait 5-10 minutes** - Render is building your backend.

Render will give you a URL like: `https://nutrivision-backend-xxxx.onrender.com`

---

### **Step 4: Deploy Frontend (1 minute)**

1. In Render dashboard → **"New +"** → **"Static Site"**

2. Select **same repository**

3. Fill in:

   | Field | Value |
   |-------|-------|
   | Name | `nutrivision-frontend` |
   | Root Directory | `frontend` |
   | Build Command | `npm install && npm run build` |
   | Publish Directory | `dist` |

4. Add **Environment Variables**:
   ```
   NODE_VERSION=18
   VITE_API_URL=https://nutrivision-backend-xxxx.onrender.com
   ```
   ⚠️ **Use YOUR actual backend URL from Step 3**

5. Click **"Create Static Site"**

**Wait 3-5 minutes** - Frontend is building.

---

### **Step 5: Fix CORS (30 seconds)**

1. Go back to your **backend service** in Render
2. Click **"Environment"** tab
3. Find `CORS_ORIGINS` and **edit it** to:
   ```
   https://YOUR-FRONTEND-URL.onrender.com,https://YOUR-BACKEND-URL.onrender.com
   ```
   (Use the actual URLs Render gave you)

4. Click **"Save Changes"**

Backend will auto-redeploy (takes 2 minutes).

---

## ✅ **Test Your Deployment**

Open these URLs in your browser:

1. **Backend Health**: `https://your-backend.onrender.com/health`
   - Should show: `{"status":"healthy",...}`

2. **API Docs**: `https://your-backend.onrender.com/docs`
   - Should show interactive API documentation

3. **Your App**: `https://your-frontend.onrender.com`
   - Should load NutriVision! 🎉

---

## ⚠️ **Important Notes**

### Free Tier Limitations:
- Backend **sleeps after 15 minutes** of inactivity
- First request after sleep takes **30-50 seconds** (cold start)
- Perfect for testing/portfolio projects

### Want No Sleep?
Upgrade backend to **Starter plan ($7/month)** in Render dashboard.

---

## 🐛 **If Something Breaks**

### Build Failed?
1. Click on your service in Render
2. Go to **"Logs"** tab
3. Look for red error messages
4. Usually it's a **missing environment variable**

### CORS Error in Browser?
Make sure `CORS_ORIGINS` has your **frontend URL** (from Step 5)

### "Service Unavailable"?
Free tier is waking up. Wait 30 seconds and refresh.

---

## 🎯 **Environment Variables Explained**

| Variable | What It Does | Already Set? |
|----------|--------------|--------------|
| `JWT_SECRET_KEY` | Secures user authentication | ⚠️ YOU MUST ADD |
| `DATABASE_URL` | Connects to your Neon PostgreSQL | ⚠️ YOU MUST ADD |
| `GROQ_API_KEY` | Powers AI chat feature | ⚠️ YOU MUST ADD |
| `CORS_ORIGINS` | Allows frontend to call backend | ⚠️ Update after deploy |
| All others | Configure AI/ML models | ✅ All set |

---

## 💰 **Cost**

- **Backend**: Free (or $7/month for no sleep)
- **Frontend**: Free forever
- **Database**: Free (Neon)
- **Total**: **$0** (or $7 if you want instant response)

---

## 🔄 **Auto-Deploy Setup**

After this setup, **every time you push to GitHub**, Render will:
1. Detect changes
2. Rebuild automatically
3. Deploy new version
4. All automated! ✨

---

## ✨ **You're Done!**

Your app is now **live on the internet**! 🎉

Share your URLs:
- **Frontend**: `https://your-frontend.onrender.com`
- **API Docs**: `https://your-backend.onrender.com/docs`

---

**Need help?** Check `RENDER_DEPLOY.md` for detailed troubleshooting.
