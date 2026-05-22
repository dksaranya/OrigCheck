"""SQLAlchemy ORM models."""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    JSON,
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class AuthenticProduct(Base):
    __tablename__ = "authentic_products"

    id = Column(String(64), primary_key=True)
    brand_id = Column(String(64), nullable=False, index=True)
    name = Column(String(512), nullable=False)
    category = Column(String(64), nullable=False, index=True)
    subcategory = Column(String(64))
    official_url = Column(String(1024))
    price = Column(Float)
    mrp = Column(Float)
    description = Column(Text)
    ingredients = Column(Text)
    images = Column(JSON, default=list)
    authorised_sellers = Column(JSON, default=list)
    chroma_id = Column(String(128))
    scraped_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    listings = relationship("Listing", back_populates="authentic_product")


class Listing(Base):
    __tablename__ = "listings"

    id = Column(String(64), primary_key=True)
    search_id = Column(String(64), index=True)
    platform = Column(String(64), nullable=False, index=True)
    product_id = Column(String(128))
    name = Column(String(512), nullable=False)
    price = Column(Float, nullable=False)
    mrp = Column(Float)
    currency = Column(String(8), default="INR")
    url = Column(String(1024))
    seller_name = Column(String(256))
    seller_rating = Column(Float)
    review_count = Column(Integer)
    description = Column(Text)
    ingredients = Column(Text)
    images = Column(JSON, default=list)
    brand = Column(String(128), index=True)
    category = Column(String(64), index=True)
    is_official = Column(Boolean, default=False)
    authentic_product_id = Column(String(64), ForeignKey("authentic_products.id"), nullable=True)
    scraped_at = Column(DateTime, default=datetime.utcnow)
    raw_metadata = Column(JSON, default=dict)

    authentic_product = relationship("AuthenticProduct", back_populates="listings")
    risk_score = relationship("RiskScore", back_populates="listing", uselist=False)
    verdict = relationship("Verdict", back_populates="listing", uselist=False)
    price_history = relationship("PriceSnapshot", back_populates="listing")


class RiskScore(Base):
    __tablename__ = "risk_scores"

    id = Column(Integer, primary_key=True, autoincrement=True)
    listing_id = Column(String(64), ForeignKey("listings.id"), unique=True)
    overall_score = Column(Float, nullable=False)
    risk_label = Column(String(32), nullable=False)
    price_score = Column(Float)
    seller_score = Column(Float)
    name_score = Column(Float)
    listing_score = Column(Float)
    review_score = Column(Float)
    triggered_flags = Column(JSON, default=list)
    signal_details = Column(JSON, default=dict)
    computed_at = Column(DateTime, default=datetime.utcnow)

    listing = relationship("Listing", back_populates="risk_score")


class Verdict(Base):
    __tablename__ = "verdicts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    listing_id = Column(String(64), ForeignKey("listings.id"), unique=True)
    verdict_text = Column(Text, nullable=False)
    verdict_label = Column(String(64))
    confidence = Column(Float)
    evidence_points = Column(JSON, default=list)
    recommended_action = Column(String(512))
    structured = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime)

    listing = relationship("Listing", back_populates="verdict")


class PriceSnapshot(Base):
    __tablename__ = "price_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    listing_id = Column(String(64), ForeignKey("listings.id"), index=True)
    price = Column(Float, nullable=False)
    mrp = Column(Float)
    recorded_at = Column(DateTime, default=datetime.utcnow, index=True)

    listing = relationship("Listing", back_populates="price_history")


class SearchCache(Base):
    __tablename__ = "search_cache"

    id = Column(String(64), primary_key=True)
    query = Column(String(512), nullable=False, index=True)
    category = Column(String(64))
    brand = Column(String(64))
    platforms = Column(JSON, default=list)
    result_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime)
