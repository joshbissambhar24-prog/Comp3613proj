"""Additive alumnus experience: details, saved opportunities, profile and demo RSVP."""
from datetime import datetime, timezone
from fastapi import Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import select

from app.dependencies.auth import AuthDep
from app.dependencies.session import SessionDep
from app.models.listing import Listing
from app.models.feature_models import AlumniProfile, EventRsvp, SavedOpportunity, OpportunityMetadata
from app.routers import router, templates
from app.routers.user_home import _csrf_token, _require_csrf


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _verified(user) -> None:
    if user.role != "alumni" or not user.email_verified:
        raise HTTPException(status_code=403, detail="Verified alumni only")


def _listing(db, listing_id: int) -> Listing:
    listing = db.get(Listing, listing_id)
    if listing is None or listing.status != "published":
        raise HTTPException(status_code=404, detail="Opportunity not found")
    return listing


@router.get("/app/opportunities/{listing_id}", response_class=HTMLResponse)
async def opportunity_details(listing_id: int, request: Request, user: AuthDep, db: SessionDep):
    _verified(user)
    listing = _listing(db, listing_id)
    details = db.exec(select(OpportunityMetadata).where(OpportunityMetadata.listing_id == listing_id)).first()
    saved = db.exec(select(SavedOpportunity).where(
        SavedOpportunity.user_id == user.id, SavedOpportunity.listing_id == listing_id
    )).first() is not None
    registered = db.exec(select(EventRsvp).where(
        EventRsvp.user_id == user.id, EventRsvp.listing_id == listing_id
    )).first() is not None
    return templates.TemplateResponse(request=request, name="opportunity-detail.html", context={
        "user": user, "listing": listing, "details": details, "saved": saved, "registered": registered,
        "csrf_token": _csrf_token(request),
    })


@router.post("/app/opportunities/{listing_id}/save")
async def save_opportunity(listing_id: int, request: Request, user: AuthDep, db: SessionDep,
                           csrf_token: str = Form(...)):
    _verified(user)
    _require_csrf(request, csrf_token)
    _listing(db, listing_id)
    saved = db.exec(select(SavedOpportunity).where(
        SavedOpportunity.user_id == user.id, SavedOpportunity.listing_id == listing_id
    )).first()
    if saved:
        db.delete(saved)
    else:
        db.add(SavedOpportunity(user_id=user.id, listing_id=listing_id))
    db.commit()
    return RedirectResponse(f"/app/opportunities/{listing_id}", status_code=303)


@router.get("/app/saved", response_class=HTMLResponse)
async def saved_opportunities(request: Request, user: AuthDep, db: SessionDep):
    _verified(user)
    saved = db.exec(select(SavedOpportunity).where(SavedOpportunity.user_id == user.id)
                    .order_by(SavedOpportunity.id.desc())).all()
    listings = [db.get(Listing, bookmark.listing_id) for bookmark in saved]
    listings = [entry for entry in listings if entry and entry.status == "published"]
    return templates.TemplateResponse(request=request, name="saved-opportunities.html", context={
        "user": user, "listings": listings,
    })


@router.get("/app/profile", response_class=HTMLResponse)
async def profile_view(request: Request, user: AuthDep, db: SessionDep):
    if user.role != "alumni":
        raise HTTPException(status_code=403, detail="Alumni account required")
    profile = db.exec(select(AlumniProfile).where(AlumniProfile.user_id == user.id)).first()
    return templates.TemplateResponse(request=request, name="alumni-profile.html", context={
        "user": user, "profile": profile, "csrf_token": _csrf_token(request),
        "notice": "Profile saved" if request.query_params.get("saved") == "1" else "",
    })


@router.post("/app/profile")
async def update_profile(request: Request, user: AuthDep, db: SessionDep,
                         csrf_token: str = Form(...), display_name: str = Form(...),
                         headline: str = Form(""), bio: str = Form(""), interests: str = Form("")):
    if user.role != "alumni":
        raise HTTPException(status_code=403, detail="Alumni account required")
    _require_csrf(request, csrf_token)
    display_name = display_name.strip()
    headline, bio, interests = headline.strip(), bio.strip(), interests.strip()
    if not (1 <= len(display_name) <= 80 and len(headline) <= 120 and
            len(bio) <= 600 and len(interests) <= 180):
        raise HTTPException(status_code=400, detail="Profile fields exceed permitted lengths")
    user.display_name = display_name
    db.add(user)
    profile = db.exec(select(AlumniProfile).where(AlumniProfile.user_id == user.id)).first()
    if profile is None:
        profile = AlumniProfile(user_id=user.id)
    profile.headline, profile.bio, profile.interests = headline, bio, interests
    db.add(profile)
    db.commit()
    return RedirectResponse("/app/profile?saved=1", status_code=303)


@router.post("/app/opportunities/{listing_id}/rsvp")
async def event_rsvp(listing_id: int, request: Request, user: AuthDep, db: SessionDep,
                     csrf_token: str = Form(...)):
    _verified(user)
    _require_csrf(request, csrf_token)
    listing = _listing(db, listing_id)
    if listing.kind != "event":
        raise HTTPException(status_code=400, detail="RSVP is available for events only")
    existing = db.exec(select(EventRsvp).where(
        EventRsvp.user_id == user.id, EventRsvp.listing_id == listing_id
    )).first()
    if existing is None:
        db.add(EventRsvp(user_id=user.id, listing_id=listing_id, registered_at=_now()))
        db.commit()
    return RedirectResponse(f"/app/opportunities/{listing_id}", status_code=303)
