"""Additional UWI Connect data models.

All tables are additive: existing User/Listing/Notification columns are unchanged.
"""
from typing import Optional
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class ListingDecision(SQLModel, table=True):
    __tablename__ = "listingdecision"
    id: Optional[int] = Field(default=None, primary_key=True)
    listing_id: int = Field(index=True, unique=True)
    admin_id: int = Field(index=True)
    reason: str
    created_at: str


class NotificationRead(SQLModel, table=True):
    __tablename__ = "notificationread"
    __table_args__ = (UniqueConstraint("user_id", "notification_id", name="uq_notification_read"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    notification_id: int = Field(index=True)
    read_at: str


class OpportunityMetadata(SQLModel, table=True):
    __tablename__ = "opportunitymetadata"
    id: Optional[int] = Field(default=None, primary_key=True)
    listing_id: int = Field(index=True, unique=True)
    organizer: str = ""
    location: str = ""
    date_or_deadline: str = ""
    application_url: str = ""


class SavedOpportunity(SQLModel, table=True):
    __tablename__ = "savedopportunity"
    __table_args__ = (UniqueConstraint("user_id", "listing_id", name="uq_saved_opportunity"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    listing_id: int = Field(index=True)


class AlumniProfile(SQLModel, table=True):
    __tablename__ = "alumniprofile"
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, unique=True)
    headline: str = ""
    bio: str = ""
    interests: str = ""


class EventRsvp(SQLModel, table=True):
    __tablename__ = "eventrsvp"
    __table_args__ = (UniqueConstraint("user_id", "listing_id", name="uq_event_rsvp"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    listing_id: int = Field(index=True)
    registered_at: str


class VerificationReview(SQLModel, table=True):
    __tablename__ = "verificationreview"
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, unique=True)
    admin_id: int = Field(index=True)
    status: str
    reason: str = ""
    reviewed_at: str
