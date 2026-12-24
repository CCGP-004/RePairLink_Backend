from pydantic import BaseModel, Field

from app.schemas.common import Latitude, Longitude, ORMModel


class TownBase(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    latitude: Latitude
    longitude: Longitude


class TownCreate(TownBase):
    pass


class TownUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    latitude: Latitude | None = None
    longitude: Longitude | None = None


class TownOut(ORMModel):
    town_id: int
    name: str
    latitude: float
    longitude: float


class NearestTownOut(BaseModel):
    town: TownOut
    distance_km: float


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)


class CategoryOut(ORMModel):
    category_id: int
    name: str
    description: str | None
