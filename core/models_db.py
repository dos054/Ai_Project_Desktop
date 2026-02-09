from datetime import datetime, date
from sqlalchemy import (
    Column, Integer, BigInteger, Float, String, Text, Date, DateTime,
    ForeignKey, Index, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True)
    product_code = Column(String(50), unique=True, nullable=False, index=True)
    name = Column(Text)
    manufacturer = Column(String(100))
    category_id = Column(Integer, index=True)
    specifications = Column(JSONB)
    registered_date = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    price_history = relationship("PriceHistory", back_populates="product")
    benchmark = relationship("ProductBenchmark", back_populates="product", uselist=False)


class PriceHistory(Base):
    __tablename__ = "price_history"

    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False, index=True)
    price = Column(Integer, nullable=False)
    crawled_date = Column(Date, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    product = relationship("Product", back_populates="price_history")


class ProductBenchmark(Base):
    __tablename__ = "product_benchmarks"

    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"), unique=True, nullable=False)
    cpu_korean_name = Column(String(100))
    cpu_english_name = Column(String(200))
    cpu_score = Column(Float)
    gpu_korean_name = Column(String(100))
    gpu_english_name = Column(String(200))
    gpu_score = Column(Float)
    created_at = Column(DateTime, default=datetime.utcnow)

    product = relationship("Product", back_populates="benchmark")


class CpuMappingRule(Base):
    __tablename__ = "cpu_mapping_rules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    korean_name = Column(String(200), index=True)
    english_name = Column(String(200))
    cpu_mark = Column(Integer)
    source = Column(String(100))


class GpuMappingRule(Base):
    __tablename__ = "gpu_mapping_rules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    gpu_name = Column(String(200), index=True)
    score = Column(Integer)
    price_usd = Column(String(50))
    gpu_id = Column(String(200))


class CrawlResult(Base):
    __tablename__ = "crawl_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    product_code = Column(String(50))
    url = Column(Text)
    name = Column(Text)
    price = Column(Integer)
    predicted_price = Column(Integer)
    rec_type = Column(String(20))
    specifications = Column(JSONB)
    crawled_at = Column(DateTime, default=datetime.utcnow, index=True)
    trend_direction = Column(String(20))
