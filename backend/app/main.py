"""
FastAPI gateway (ARCHITECTURE.md component 2) implementing the routes in
API_SPEC.md. Wires together the modules built in earlier phases:
nutrition (calories/macros), guardrails (allergy/condition checks), rag
(chatbot), plus vision/speech (mock-backed until real checkpoints exist)
and portion estimation.

Run with: uvicorn app.main:app --reload   (see SETUP.md)
"""

import os
import uuid
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv

# Load .env from the backend/ directory (one level above this file's app/ dir),
# so it works regardless of the CWD from which uvicorn is launched.
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_env_path, override=True)

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .auth.security import create_access_token, decode_access_token, hash_password, verify_password
from .db.models import GuardrailStatus as DBGuardrailStatus
from .db.models import MealItem, MealLog, MealSource, MedicalProfile, User
from .db.session import get_db, init_db
from .guardrails.engine import check_meal, evaluate_meal
from .guardrails.models import GuardrailCheckInput, GuardrailCheckResponse, MealItemRow, MedicalProfile as MedicalProfileSchema
from .nutrition.calculator import compute_item_nutrition
from .nutrition.database import NUTRITION_DB
from .nutrition.food_data import search_foods as search_catalog
from .portion.estimator import estimate_meal_from_detections, estimate_meal_from_voice
from .rag.chat import answer_chat
from .rag.models import ChatRequest, ChatResponse
from .schemas import (
    HealthMetricIn,
    HealthMetricOut,
    LoginRequest,
    MealItemOut,
    MealItemPatchRequest,
    MealItemCreateRequest,
    ManualMealCreateRequest,
    MealLogSummary,
    MealResponse,
    MealTotalOut,
    ProfileResponse,
    ProfileUpdateRequest,
    SignupRequest,
    TokenResponse,
    UserResponse,
    GoalIn,
    ActivityIn,
)
from .speech.nlp_parser import parse_transcript
from .speech.transcriber import get_transcriber
from .vision.detector import get_detector, vision_status
from .health import get_health_status

from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from .middleware import ErrorHandlerMiddleware, RequestLoggingMiddleware, SimpleRateLimitMiddleware
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO if os.environ.get("ENV", "development").lower() == "production" else logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPI(title="NutriVision API", version="0.1.0")

# Add middleware (order matters - last added is executed first)
app.add_middleware(ErrorHandlerMiddleware)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(SimpleRateLimitMiddleware, max_requests=100, window_seconds=60)

allowed_origins = [origin.strip() for origin in os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"
MAX_PHOTO_BYTES = 10 * 1024 * 1024
UPLOADS_DIR = Path(__file__).resolve().parent.parent / "uploads"
UPLOADS_DIR.mkdir(exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOADS_DIR), name="uploads")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{API_PREFIX}/auth/login")


@app.on_event("startup")
def on_startup() -> None:
    if os.environ.get("ENV", "development").lower() == "production" and os.environ.get("JWT_SECRET_KEY", "dev-only-change-me") == "dev-only-change-me":
        raise RuntimeError("JWT_SECRET_KEY must be set in production")
    init_db()


# ---------------------------------------------------------------- helpers

@app.get("/health")
def health_check():
    """Health check endpoint for monitoring and load balancers."""
    return get_health_status()


@app.get("/")
def root():
    """Root endpoint."""
    return {
        "app": "NutriVision API",
        "version": "0.1.0",
        "status": "running",
        "docs": "/docs",
        "health": "/health"
    }


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    user_id = decode_access_token(token)
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


def require_self(user_id: str, current_user: User) -> None:
    if user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this user")


def profile_to_schema(profile: Optional[MedicalProfile]) -> MedicalProfileSchema:
    if profile is None:
        return MedicalProfileSchema(allergies=[], conditions=[])
    return MedicalProfileSchema(allergies=profile.allergies or [], conditions=profile.conditions or [])


def row_to_out(row_id: str, row: MealItemRow) -> MealItemOut:
    return MealItemOut(
        id=row_id,
        food_label=row.food_label,
        confidence=row.confidence,
        est_grams=row.est_grams,
        calories=row.calories,
        protein_g=row.protein_g,
        carbs_g=row.carbs_g,
        fat_g=row.fat_g,
        guardrail_status=row.guardrail_status,
        guardrail_reason=row.guardrail_reason,
    )


def compute_total(rows: List[MealItemRow]) -> MealTotalOut:
    ok_rows = [r for r in rows if r.nutrition_status == "ok"]
    return MealTotalOut(
        calories=round(sum(r.calories or 0 for r in ok_rows)),
        protein_g=round(sum(r.protein_g or 0 for r in ok_rows), 1),
        carbs_g=round(sum(r.carbs_g or 0 for r in ok_rows), 1),
        fat_g=round(sum(r.fat_g or 0 for r in ok_rows), 1),
    )


def persist_meal(db: Session, user_id: str, source: MealSource, rows: List[MealItemRow], raw_image_url: Optional[str] = None) -> MealLog:
    meal_log = MealLog(user_id=user_id, source=source, raw_image_url=raw_image_url)
    db.add(meal_log)
    db.flush()  # assigns meal_log.id

    for row in rows:
        db.add(
            MealItem(
                meal_log_id=meal_log.id,
                food_label=row.food_label,
                confidence=row.confidence,
                est_grams=row.est_grams,
                calories=row.calories,
                protein_g=row.protein_g,
                carbs_g=row.carbs_g,
                fat_g=row.fat_g,
                guardrail_status=DBGuardrailStatus(row.guardrail_status),
                guardrail_reason=row.guardrail_reason,
            )
        )
    db.commit()
    db.refresh(meal_log)
    return meal_log


def meal_log_to_response(meal_log: MealLog, transcript: Optional[str] = None) -> MealResponse:
    is_confirmed = meal_log.confirmed == "true"
    items_out = [
        MealItemOut(
            id=item.id,
            food_label=item.food_label,
            confidence=item.confidence,
            est_grams=item.est_grams,
            confirmed_grams=item.est_grams if is_confirmed else None,
            calories=item.calories,
            protein_g=item.protein_g,
            carbs_g=item.carbs_g,
            fat_g=item.fat_g,
            guardrail_status=item.guardrail_status.value,
            guardrail_reason=item.guardrail_reason,
        )
        for item in meal_log.items
    ]
    ok_items = [i for i in meal_log.items if i.calories is not None]
    total = MealTotalOut(
        calories=round(sum(i.calories or 0 for i in ok_items)),
        protein_g=round(sum(i.protein_g or 0 for i in ok_items), 1),
        carbs_g=round(sum(i.carbs_g or 0 for i in ok_items), 1),
        fat_g=round(sum(i.fat_g or 0 for i in ok_items), 1),
    )
    needs_review = any(i.guardrail_status.value == "unknown" for i in meal_log.items)
    return MealResponse(
        meal_log_id=meal_log.id,
        items=items_out,
        total=total,
        transcript=transcript,
        needs_manual_review=needs_review,
        confirmed=is_confirmed,
        image_url=meal_log.raw_image_url,
        meal_type=meal_log.meal_type,
        source=meal_log.source.value,
    )


# -------------------------------------------------------------------- auth

@app.post(f"{API_PREFIX}/auth/signup", response_model=TokenResponse)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(name=payload.name, email=payload.email, hashed_password=hash_password(payload.password))
    db.add(user)
    db.flush()
    db.add(MedicalProfile(user_id=user.id, allergies=[], conditions=[]))
    db.commit()
    db.refresh(user)

    return TokenResponse(access_token=create_access_token(user.id), user=UserResponse(id=user.id, name=user.name, email=user.email))


@app.post(f"{API_PREFIX}/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    return TokenResponse(access_token=create_access_token(user.id), user=UserResponse(id=user.id, name=user.name, email=user.email))


# ------------------------------------------------------------- user/profile

@app.get(f"{API_PREFIX}/users/{{user_id}}/profile", response_model=ProfileResponse)
def get_profile(user_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_self(user_id, current_user)
    profile = db.query(MedicalProfile).filter(MedicalProfile.user_id == user_id).first()
    # Coerce JSON column values to plain list[str] — SQLite can occasionally
    # return None when the default= didn't fire on an old row.
    raw_allergies = profile.allergies if profile else None
    raw_conditions = profile.conditions if profile else None
    return ProfileResponse(
        id=current_user.id,
        name=current_user.name,
        email=current_user.email,
        allergies=[str(v) for v in raw_allergies] if isinstance(raw_allergies, list) else [],
        conditions=[str(v) for v in raw_conditions] if isinstance(raw_conditions, list) else [],
    )


@app.put(f"{API_PREFIX}/users/{{user_id}}/profile", response_model=ProfileResponse)
def update_profile(
    user_id: str,
    payload: ProfileUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_self(user_id, current_user)
    profile = db.query(MedicalProfile).filter(MedicalProfile.user_id == user_id).first()
    if profile is None:
        profile = MedicalProfile(user_id=user_id)
        db.add(profile)
    profile.allergies = payload.allergies
    profile.conditions = payload.conditions
    db.commit()

    return ProfileResponse(
        id=current_user.id,
        name=current_user.name,
        email=current_user.email,
        allergies=[str(v) for v in profile.allergies] if isinstance(profile.allergies, list) else [],
        conditions=[str(v) for v in profile.conditions] if isinstance(profile.conditions, list) else [],
    )


# ------------------------------------------------------------ meal logging

@app.get(f"{API_PREFIX}/nutrition/foods")
def search_foods(query: str = ""):
    return [{"food_label": food["label"], "display_name": food["display_name"], "serving_g": food["serving_g"], "units": food["units"], "diet": food["diet"], "per_100g": {key: food[key] for key in ("kcal", "protein", "carbs", "fat")}, "per_serving": {key: round(food[key] * food["serving_g"] / 100, 1) for key in ("kcal", "protein", "carbs", "fat")}} for food in search_catalog(query)][:20]


@app.post(f"{API_PREFIX}/meals/manual", response_model=MealResponse)
def create_manual_meal(payload: ManualMealCreateRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if payload.meal_type not in {"breakfast", "lunch", "dinner", "snack"}:
        raise HTTPException(422, "Invalid meal type")
    from .nutrition.models import FoodItemInput
    profile = db.query(MedicalProfile).filter(MedicalProfile.user_id == current_user.id).first()

    item_inputs = []
    if payload.items and len(payload.items) > 0:
        for it in payload.items:
            item_inputs.append(compute_item_nutrition(FoodItemInput(food_label=it.food_label, estimated_grams=it.est_grams)))
    elif payload.food_label and payload.est_grams:
        item_inputs.append(compute_item_nutrition(FoodItemInput(food_label=payload.food_label, estimated_grams=payload.est_grams)))
    else:
        raise HTTPException(422, "Must provide food items")

    rows = evaluate_meal(item_inputs, profile_to_schema(profile))
    meal = persist_meal(db, current_user.id, MealSource.manual, rows)
    meal.meal_type = payload.meal_type
    meal.confirmed = "true"
    db.commit(); db.refresh(meal)
    return meal_log_to_response(meal)

@app.post(f"{API_PREFIX}/meals/photo", response_model=MealResponse)
async def log_meal_photo(
    user_id: str = Form(...),
    reference_object_px: Optional[float] = Form(None),
    reference_object_real_cm: Optional[float] = Form(None),
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_self(user_id, current_user)
    image_bytes = await image.read()
    if not image.content_type or not image.content_type.startswith("image/"):
        raise HTTPException(status_code=415, detail="Upload an image file")
    if not image_bytes or len(image_bytes) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=413, detail="Image must be between 1 byte and 10 MB")

    try:
        detections = get_detector().detect(image_bytes, filename=image.filename)
        food_items = estimate_meal_from_detections(detections, reference_object_px, reference_object_real_cm)
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if not detections:
        raise HTTPException(status_code=422, detail="No items detected in image")

    nutrition_results = [compute_item_nutrition(i) for i in food_items]

    profile = db.query(MedicalProfile).filter(MedicalProfile.user_id == user_id).first()
    rows = evaluate_meal(nutrition_results, profile_to_schema(profile))

    suffix = ".jpg" if image.content_type == "image/jpeg" else ".png" if image.content_type == "image/png" else ".webp"
    image_name = f"{uuid.uuid4()}{suffix}"
    (UPLOADS_DIR / image_name).write_bytes(image_bytes)
    meal_log = persist_meal(db, user_id, MealSource.photo, rows, raw_image_url=f"/uploads/{image_name}")
    response = meal_log_to_response(meal_log)
    response.needs_manual_review = (
        reference_object_px is None or reference_object_real_cm is None
        or any((item.confidence or 0) < 0.8 for item in meal_log.items)
        or response.needs_manual_review
    )
    return response


@app.get(f"{API_PREFIX}/vision/status")
def get_vision_status():
    return vision_status()


@app.post(f"{API_PREFIX}/meals/voice", response_model=MealResponse)
async def log_meal_voice(
    user_id: str = Form(...),
    audio: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_self(user_id, current_user)
    audio_bytes = await audio.read()

    try:
        transcript = get_transcriber().transcribe(audio_bytes)
    except (RuntimeError, FileNotFoundError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    parsed = parse_transcript(transcript)
    if not parsed:
        raise HTTPException(
            status_code=422,
            detail={"message": "Could not confidently parse any food items", "transcript": transcript},
        )

    food_items = estimate_meal_from_voice(parsed)
    nutrition_results = [compute_item_nutrition(i) for i in food_items]

    profile = db.query(MedicalProfile).filter(MedicalProfile.user_id == user_id).first()
    rows = evaluate_meal(nutrition_results, profile_to_schema(profile))

    meal_log = persist_meal(db, user_id, MealSource.voice, rows)
    response = meal_log_to_response(meal_log, transcript=transcript)
    response.needs_manual_review = any(item["confidence"] < .8 for item in parsed)
    return response


@app.patch(f"{API_PREFIX}/meals/{{meal_log_id}}/items/{{item_id}}", response_model=MealItemOut)
def patch_meal_item(
    meal_log_id: str,
    item_id: str,
    payload: MealItemPatchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.get(MealItem, item_id)
    if item is None or item.meal_log_id != meal_log_id:
        raise HTTPException(status_code=404, detail="Meal item not found")
    require_self(item.meal_log.user_id, current_user)

    food_label = payload.food_label or item.food_label
    new_grams = payload.confirmed_grams if payload.confirmed_grams is not None else payload.est_grams
    est_grams = new_grams if new_grams is not None else item.est_grams

    from .nutrition.models import FoodItemInput

    nutrition_result = compute_item_nutrition(
        FoodItemInput(food_label=food_label, estimated_grams=est_grams, confidence=item.confidence)
    )
    profile = db.query(MedicalProfile).filter(MedicalProfile.user_id == item.meal_log.user_id).first()
    [row] = evaluate_meal([nutrition_result], profile_to_schema(profile))

    item.food_label = row.food_label
    item.est_grams = row.est_grams
    item.calories = row.calories
    item.protein_g = row.protein_g
    item.carbs_g = row.carbs_g
    item.fat_g = row.fat_g
    item.guardrail_status = DBGuardrailStatus(row.guardrail_status)
    item.guardrail_reason = row.guardrail_reason
    db.commit()
    db.refresh(item)

    return row_to_out(item.id, row)


@app.post(f"{API_PREFIX}/meals/{{meal_log_id}}/items", response_model=MealItemOut)
def add_meal_item(
    meal_log_id: str,
    payload: MealItemCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    meal_log = db.get(MealLog, meal_log_id)
    if meal_log is None:
        raise HTTPException(status_code=404, detail="Meal log not found")
    require_self(meal_log.user_id, current_user)
    from .nutrition.models import FoodItemInput
    [row] = evaluate_meal([compute_item_nutrition(FoodItemInput(food_label=payload.food_label, estimated_grams=payload.est_grams))], profile_to_schema(meal_log.user.medical_profile))
    item = MealItem(meal_log_id=meal_log.id, food_label=row.food_label, confidence=None, est_grams=row.est_grams, calories=row.calories, protein_g=row.protein_g, carbs_g=row.carbs_g, fat_g=row.fat_g, guardrail_status=DBGuardrailStatus(row.guardrail_status), guardrail_reason=row.guardrail_reason)
    db.add(item)
    db.commit()
    db.refresh(item)
    return row_to_out(item.id, row)


@app.delete(f"{API_PREFIX}/meals/{{meal_log_id}}/items/{{item_id}}", status_code=status.HTTP_204_NO_CONTENT)
def delete_meal_item(meal_log_id: str, item_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    item = db.get(MealItem, item_id)
    if item is None or item.meal_log_id != meal_log_id:
        raise HTTPException(status_code=404, detail="Meal item not found")
    require_self(item.meal_log.user_id, current_user)
    db.delete(item)
    db.commit()


@app.get(f"{API_PREFIX}/meals/{{meal_log_id}}", response_model=MealResponse)
def get_meal(
    meal_log_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    meal_log = db.get(MealLog, meal_log_id)
    if meal_log is None:
        raise HTTPException(status_code=404, detail="Meal log not found")
    require_self(meal_log.user_id, current_user)
    return meal_log_to_response(meal_log)


@app.post(f"{API_PREFIX}/meals/{{meal_log_id}}/confirm", response_model=MealResponse)
def confirm_meal(
    meal_log_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    meal_log = db.get(MealLog, meal_log_id)
    if meal_log is None:
        raise HTTPException(status_code=404, detail="Meal log not found")
    require_self(meal_log.user_id, current_user)

    meal_log.confirmed = "true"
    db.commit()
    db.refresh(meal_log)
    return meal_log_to_response(meal_log)


# ---------------------------------------------------------------- history

@app.get(f"{API_PREFIX}/users/{{user_id}}/meals", response_model=List[MealLogSummary])
def list_meals(
    user_id: str,
    from_: Optional[datetime] = None,
    to: Optional[datetime] = None,
    confirmed_only: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_self(user_id, current_user)
    query = db.query(MealLog).filter(MealLog.user_id == user_id)
    if confirmed_only:
        query = query.filter(MealLog.confirmed == "true")
    if from_:
        query = query.filter(MealLog.logged_at >= from_)
    if to:
        query = query.filter(MealLog.logged_at <= to)

    summaries = []
    for meal_log in query.order_by(MealLog.logged_at.desc()).all():
        response = meal_log_to_response(meal_log)
        summaries.append(
            MealLogSummary(
                meal_log_id=meal_log.id,
                logged_at=meal_log.logged_at,
                source=meal_log.source.value,
                items=response.items,
                total=response.total,
                confirmed=(meal_log.confirmed == "true"),
                image_url=meal_log.raw_image_url,
                meal_type=meal_log.meal_type,
            )
        )
    return summaries


@app.get(f"{API_PREFIX}/users/{{user_id}}/health-metrics", response_model=List[HealthMetricOut])
def list_health_metrics(
    user_id: str,
    type: Optional[str] = None,
    from_: Optional[datetime] = None,
    to: Optional[datetime] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_self(user_id, current_user)
    from .db.models import HealthMetric

    query = db.query(HealthMetric).filter(HealthMetric.user_id == user_id)
    if type:
        query = query.filter(HealthMetric.metric_type == type)
    if from_:
        query = query.filter(HealthMetric.recorded_at >= from_)
    if to:
        query = query.filter(HealthMetric.recorded_at <= to)

    return [
        HealthMetricOut(
            id=m.id, metric_type=m.metric_type.value, value=m.value, unit=m.unit, recorded_at=m.recorded_at
        )
        for m in query.order_by(HealthMetric.recorded_at.desc()).all()
    ]


@app.post(f"{API_PREFIX}/users/{{user_id}}/health-metrics", response_model=HealthMetricOut)
def add_health_metric(
    user_id: str,
    payload: HealthMetricIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_self(user_id, current_user)
    from .db.models import HealthMetric

    metric = HealthMetric(user_id=user_id, metric_type=payload.metric_type, value=payload.value, unit=payload.unit)
    db.add(metric)
    db.commit()
    db.refresh(metric)
    return HealthMetricOut(
        id=metric.id,
        metric_type=metric.metric_type.value,
        value=metric.value,
        unit=metric.unit,
        recorded_at=metric.recorded_at,
    )


# ------------------------------------------------------------- guardrails

@app.put(f"{API_PREFIX}/users/{{user_id}}/goals")
def put_goals(user_id: str, payload: GoalIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_self(user_id, current_user)
    from .db.models import FitnessGoal
    from .fitness.calculator import ACTIVITY, targets
    if payload.sex not in {"male", "female"} or payload.activity_level not in ACTIVITY or payload.goal not in {"lose", "maintain", "gain", "fitness", "general_fitness"} or payload.diet_preference not in {"veg", "non_veg", "eggetarian", "vegan"}: raise HTTPException(422, "Invalid goal profile")
    try:
        calculated = targets(**payload.model_dump(exclude={"diet_preference"}))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    goal = db.get(FitnessGoal, user_id) or FitnessGoal(user_id=user_id)
    for key, value in payload.model_dump().items(): setattr(goal, key, value)
    db.add(goal); db.commit()
    return {**payload.model_dump(), **calculated}

@app.get(f"{API_PREFIX}/users/{{user_id}}/goals")
def get_goals(user_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_self(user_id, current_user)
    from .db.models import FitnessGoal
    from .fitness.calculator import targets
    goal = db.get(FitnessGoal, user_id)
    if not goal: raise HTTPException(404, "Set goals first")
    values = {key: getattr(goal, key) for key in GoalIn.model_fields}
    return {**values, **targets(**{key: value for key, value in values.items() if key != "diet_preference"})}

@app.post(f"{API_PREFIX}/users/{{user_id}}/activities")
def add_activity(user_id: str, payload: ActivityIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_self(user_id, current_user)
    from .db.models import ActivityLog, FitnessGoal
    from .fitness.activities import MET, calories_burned
    goal = db.get(FitnessGoal, user_id)
    if not goal: raise HTTPException(400, "Set goals before logging activity")
    if payload.activity_type not in MET or payload.intensity not in MET[payload.activity_type]: raise HTTPException(422, "Unsupported activity or intensity")
    activity = ActivityLog(user_id=user_id, activity_type=payload.activity_type, duration_minutes=payload.duration_minutes, intensity=payload.intensity)
    db.add(activity); db.commit(); db.refresh(activity)
    return {"id": activity.id, **payload.model_dump(), "calories_burned": calories_burned(payload.activity_type, payload.intensity, payload.duration_minutes, goal.weight_kg), "logged_at": activity.logged_at}

@app.get(f"{API_PREFIX}/users/{{user_id}}/activities")
def list_activities(user_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_self(user_id, current_user)
    from .db.models import ActivityLog, FitnessGoal
    from .fitness.activities import calories_burned
    goal = db.get(FitnessGoal, user_id)
    return [{"id": item.id, "activity_type": item.activity_type, "duration_minutes": item.duration_minutes, "intensity": item.intensity, "logged_at": item.logged_at, "calories_burned": calories_burned(item.activity_type, item.intensity, item.duration_minutes, goal.weight_kg)} for item in db.query(ActivityLog).filter_by(user_id=user_id).order_by(ActivityLog.logged_at.desc()).all()]

@app.delete(f"{API_PREFIX}/users/{{user_id}}/activities/{{activity_id}}", status_code=204)
def delete_activity(user_id: str, activity_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_self(user_id, current_user)
    from .db.models import ActivityLog
    item = db.get(ActivityLog, activity_id)
    if not item or item.user_id != user_id: raise HTTPException(404, "Activity not found")
    db.delete(item); db.commit()

@app.get(f"{API_PREFIX}/users/{{user_id}}/daily-summary")
def daily_summary(user_id: str, date: date, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_self(user_id, current_user)
    from .db.models import ActivityLog, FitnessGoal
    from .fitness.activities import calories_burned
    from .fitness.calculator import targets
    goal = db.get(FitnessGoal, user_id)
    start, end = datetime.combine(date, time.min, tzinfo=timezone.utc), datetime.combine(date + timedelta(days=1), time.min, tzinfo=timezone.utc)
    meals = db.query(MealLog).filter(MealLog.user_id == user_id, MealLog.logged_at >= start, MealLog.logged_at < end, MealLog.confirmed == "true").all()
    consumed = {"calories": sum(item.calories or 0 for meal in meals for item in meal.items), "protein_g": sum(item.protein_g or 0 for meal in meals for item in meal.items), "carbs_g": sum(item.carbs_g or 0 for meal in meals for item in meal.items), "fat_g": sum(item.fat_g or 0 for meal in meals for item in meal.items)}
    activities = db.query(ActivityLog).filter(ActivityLog.user_id == user_id, ActivityLog.logged_at >= start, ActivityLog.logged_at < end).all()
    if goal:
        burned = sum(calories_burned(item.activity_type, item.intensity, item.duration_minutes, goal.weight_kg) for item in activities)
        target = targets(goal.age, goal.sex, goal.height_cm, goal.weight_kg, goal.activity_level, goal.goal)
    else:
        raise HTTPException(409, "Complete and save your profile before viewing nutrition targets")
    from .nutrition.food_data import FOOD_DATA_SOURCE
    return {
        "date": str(date),
        "target": target,
        "food_data_source": FOOD_DATA_SOURCE,
        "consumed": {key: round(value, 1) for key, value in consumed.items()},
        "burned": burned,
        "remaining": {
            "calories": round(target["calories"] + burned - consumed["calories"]),
            "protein_g": round(target["protein_g"] - consumed["protein_g"], 1),
            "carbs_g": round(target["carbs_g"] - consumed["carbs_g"], 1),
            "fat_g": round(target["fat_g"] - consumed["fat_g"], 1)
        }
    }


@app.get(f"{API_PREFIX}/users/{{user_id}}/weekly-summary")
def weekly_summary(
    user_id: str,
    anchor_date: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Return 7-day nutrition consumed vs target data.

    The week window is the 7 days ending on *anchor_date* (inclusive).
    Defaults to today so the most recent 7 days are always shown.
    """
    require_self(user_id, current_user)
    from .db.models import FitnessGoal
    from .fitness.calculator import targets
    from .nutrition.food_data import FOOD_DATA_SOURCE

    goal = db.get(FitnessGoal, user_id)
    if not goal:
        raise HTTPException(409, "Complete and save your profile before viewing nutrition targets")

    target = targets(goal.age, goal.sex, goal.height_cm, goal.weight_kg, goal.activity_level, goal.goal)

    end_day = anchor_date or date.today()
    days = [end_day - timedelta(days=i) for i in range(6, -1, -1)]  # oldest → newest

    result = []
    for day in days:
        day_start = datetime.combine(day, time.min, tzinfo=timezone.utc)
        day_end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=timezone.utc)
        meals = (
            db.query(MealLog)
            .filter(
                MealLog.user_id == user_id,
                MealLog.logged_at >= day_start,
                MealLog.logged_at < day_end,
                MealLog.confirmed == "true"
            )
            .all()
        )
        consumed = {
            "calories": round(sum(item.calories or 0 for m in meals for item in m.items), 1),
            "protein_g": round(sum(item.protein_g or 0 for m in meals for item in m.items), 1),
            "carbs_g": round(sum(item.carbs_g or 0 for m in meals for item in m.items), 1),
            "fat_g": round(sum(item.fat_g or 0 for m in meals for item in m.items), 1),
        }
        result.append({
            "date": str(day),
            "day_label": day.strftime("%a"),          # "Mon", "Tue", …
            "day_short": day.strftime("%b %d"),       # "Oct 04"
            "consumed": consumed,
            "target": {
                "calories": target["calories"],
                "protein_g": target["protein_g"],
                "carbs_g": target["carbs_g"],
                "fat_g": target["fat_g"],
            },
            "has_data": any(v > 0 for v in consumed.values()),
        })

    totals_consumed = {
        k: round(sum(d["consumed"][k] for d in result), 1)
        for k in ("calories", "protein_g", "carbs_g", "fat_g")
    }
    avg_consumed = {k: round(v / 7, 1) for k, v in totals_consumed.items()}

    return {
        "week_start": str(days[0]),
        "week_end": str(days[-1]),
        "days": result,
        "target": target,
        "totals_consumed": totals_consumed,
        "avg_consumed": avg_consumed,
        "food_data_source": FOOD_DATA_SOURCE,
    }



@app.get(f"{API_PREFIX}/users/{{user_id}}/meal-suggestions")
def meal_suggestions(user_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_self(user_id, current_user)
    profile = db.query(MedicalProfile).filter_by(user_id=user_id).first()
    from .db.models import FitnessGoal
    from .nutrition.food_data import FOODS
    from .guardrails.database import get_food_health_profile
    goal = db.get(FitnessGoal, user_id)
    diet_pref = goal.diet_preference if goal else "veg"
    options = []
    for food in FOODS.values():
        if diet_pref == "vegan" and food["diet"] != "vegan": continue
        if diet_pref == "veg" and food["diet"] not in {"veg", "vegan"}: continue
        if diet_pref == "eggetarian" and food["diet"] not in {"veg", "vegan", "eggetarian"}: continue
        if profile and set(food["allergens"]).intersection(profile.allergies or []): continue
        if profile and set(food.get("cautions", {})).intersection(profile.conditions or []): continue
        options.append({"food_label": food["label"], "display_name": food["display_name"], "serving_g": food["serving_g"], "reason": "Matches your diet preference and has no declared allergen conflict."})
    return options[:3]

@app.post(f"{API_PREFIX}/guardrails/check", response_model=GuardrailCheckResponse)
def guardrails_check(
    user_id: str,
    items: List[GuardrailCheckInput],
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_self(user_id, current_user)
    profile = db.query(MedicalProfile).filter(MedicalProfile.user_id == user_id).first()
    return check_meal(items, profile_to_schema(profile))


# -------------------------------------------------------------------- chat

@app.post(f"{API_PREFIX}/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    require_self(payload.user_id, current_user)

    latest_meal = (
        db.query(MealLog)
        .filter(MealLog.user_id == payload.user_id)
        .order_by(MealLog.logged_at.desc())
        .first()
    )
    meal_rows: List[MealItemRow] = []
    if latest_meal:
        for item in latest_meal.items:
            meal_rows.append(
                MealItemRow(
                    food_label=item.food_label,
                    confidence=item.confidence,
                    est_grams=item.est_grams,
                    calories=item.calories,
                    protein_g=item.protein_g,
                    carbs_g=item.carbs_g,
                    fat_g=item.fat_g,
                    nutrition_status="ok" if item.calories is not None else "unknown",
                    guardrail_status=item.guardrail_status.value,
                    guardrail_reason=item.guardrail_reason,
                )
            )

    # Build user profile context so the AI can answer "how is my profile" etc.
    user_profile_ctx: dict = {"name": current_user.name}
    from .db.models import FitnessGoal
    goal_row = db.query(FitnessGoal).filter(FitnessGoal.user_id == payload.user_id).first()
    if goal_row:
        user_profile_ctx = {
            "name": current_user.name,
            "age": goal_row.age,
            "sex": goal_row.sex,
            "weight_kg": goal_row.weight_kg,
            "height_cm": goal_row.height_cm,
            "activity_level": goal_row.activity_level,
            "goal": goal_row.goal,
            "diet_preference": goal_row.diet_preference,
        }
    med = db.query(MedicalProfile).filter(MedicalProfile.user_id == payload.user_id).first()
    if med:
        user_profile_ctx["conditions"] = med.conditions or []
        user_profile_ctx["allergies"] = med.allergies or []

    # Provide Groq a bounded, server-built view of every user-facing section.
    # The client never receives or sends the provider key or another user's data.
    recent_meals = (
        db.query(MealLog)
        .filter(MealLog.user_id == payload.user_id, MealLog.confirmed == "true")
        .order_by(MealLog.logged_at.desc())
        .limit(20)
        .all()
    )
    today_start = datetime.combine(date.today(), time.min, tzinfo=timezone.utc)
    today_meals = [meal for meal in recent_meals if meal.logged_at and meal.logged_at >= today_start]
    consumed = {
        "calories": round(sum(item.calories or 0 for meal in today_meals for item in meal.items), 1),
        "protein_g": round(sum(item.protein_g or 0 for meal in today_meals for item in meal.items), 1),
        "carbs_g": round(sum(item.carbs_g or 0 for meal in today_meals for item in meal.items), 1),
        "fat_g": round(sum(item.fat_g or 0 for meal in today_meals for item in meal.items), 1),
    }
    dashboard = {"date": str(date.today()), "consumed_today": consumed}
    if goal_row:
        from .fitness.calculator import targets
        target = targets(goal_row.age, goal_row.sex, goal_row.height_cm, goal_row.weight_kg, goal_row.activity_level, goal_row.goal)
        dashboard["target"] = {key: target[key] for key in ("calories", "protein_g", "carbs_g", "fat_g")}
        dashboard["remaining"] = {
            key: round(dashboard["target"][key] - consumed[key], 1)
            for key in consumed
        }

    from .db.models import HealthMetric
    health_metrics = (
        db.query(HealthMetric)
        .filter(HealthMetric.user_id == payload.user_id)
        .order_by(HealthMetric.recorded_at.desc())
        .limit(30)
        .all()
    )
    app_data = {
        "dashboard": dashboard,
        "meal_history": [
            {
                "logged_at": meal.logged_at,
                "meal_type": meal.meal_type,
                "source": meal.source.value,
                "items": [
                    {"food": item.food_label, "grams": item.est_grams, "calories": item.calories, "protein_g": item.protein_g, "carbs_g": item.carbs_g, "fat_g": item.fat_g}
                    for item in meal.items
                ],
            }
            for meal in recent_meals
        ],
        "health_metrics": [
            {"recorded_at": metric.recorded_at, "type": metric.metric_type.value, "value": metric.value, "unit": metric.unit}
            for metric in health_metrics
        ],
    }

    try:
        return answer_chat(payload, meal_items=meal_rows, user_profile=user_profile_ctx, app_data=app_data)
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chat service error: {str(e)}")
