from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

CITY_CENTERS = {"Bengaluru": (12.9716,77.5946), "Mumbai": (19.076,72.8777), "Delhi": (28.6139,77.209), "Hyderabad": (17.385,78.4867), "Chennai": (13.0827,80.2707), "Pune": (18.5204,73.8567)}
Diet = Literal["veg","jain","eggetarian","nonveg"]
def normalize_allergen(s: str) -> str:
    s=s.strip().lower().replace("-","_").replace(" ","_")
    aliases={"peanuts":"peanut","groundnut":"peanut","groundnuts":"peanut","milk":"dairy","lactose":"dairy","eggs":"egg","wheat":"gluten","nuts":"tree_nut","tree_nuts":"tree_nut","soya":"soy","prawn":"shellfish","prawns":"shellfish","shrimp":"shellfish","crab":"shellfish"}
    return aliases.get(s,s)
class Profile(BaseModel):
    diet: Diet="veg"
    allergens: list[str]=Field(default_factory=list,max_length=30)
    city: str="Pune"
    budget: int=Field(500,ge=1,le=100000)
    address: str=Field("",max_length=400)
    lat: float|None=Field(None,ge=-90,le=90)
    lng: float|None=Field(None,ge=-180,le=180)
    @field_validator("city")
    @classmethod
    def supported_city(cls,v):
        if v.lower()=="bangalore": return "Bengaluru"
        for city in CITY_CENTERS:
            if v.strip().lower()==city.lower(): return city
        raise ValueError("Choose one of the six supported cities")
    @field_validator("allergens")
    @classmethod
    def allergens_normalized(cls,v):
        return sorted(set(normalize_allergen(x) for x in v if x.strip()))
    @model_validator(mode="after")
    def location_pair(self):
        if (self.lat is None)!=(self.lng is None): raise ValueError("Supply both latitude and longitude")
        return self
class Signup(BaseModel):
    email: str=Field(min_length=3,max_length=254,pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str=Field(min_length=8,max_length=128)
    profile: Profile
class Login(BaseModel):
    email: str=Field(max_length=254)
    password: str=Field(max_length=128)
class ForgotPassword(BaseModel):
    email: str=Field(min_length=3,max_length=254,pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
class ResetPassword(BaseModel):
    token: str=Field(min_length=32,max_length=128,pattern=r"^[A-Za-z0-9_-]+$")
    new_password: str=Field(min_length=8,max_length=128)
class RecoveryReset(BaseModel):
    email: str=Field(min_length=3,max_length=254,pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    recovery_code: str=Field(min_length=16,max_length=80)
    new_password: str=Field(min_length=8,max_length=128)
class Reauthenticate(BaseModel):
    current_password: str=Field(min_length=8,max_length=128)
class ChangePassword(Reauthenticate):
    new_password: str=Field(min_length=8,max_length=128)
class CartPolicy(BaseModel):
    allergens: list[str]=Field(default_factory=list,max_length=30)
    diets: list[Diet]=Field(default_factory=list,max_length=4)
    max_delivery_minutes: int|None=Field(None,ge=1)
    @field_validator("allergens")
    @classmethod
    def normalize(cls,v):
        return sorted(set(normalize_allergen(x) for x in v if x.strip()))
class Dish(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int
    restaurant_name: str
    cuisine: str
class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    distance_km: float
    eta_minutes: int
    price_band: int
    dishes: list[Dish]
class CartItem(Dish):
    quantity: int
    subtotal: int
class Cart(BaseModel):
    items: list[CartItem]
    total: int
    currency: str="INR"
    budget: int
    revision: int
    eta_minutes: int
    requires_extra_confirmation: bool
    delivery_address: str
    constraints: CartPolicy=Field(default_factory=CartPolicy)
class Preview(Cart):
    confirmation_id: str
    expires_at: float
    warnings: list[str]=Field(default_factory=list)
class Order(BaseModel):
    order_id: str
    status: str
    items: list[CartItem]
    total: int
    currency: str="INR"
    created_at: float
    eta_minutes: int
    delivery_address: str
    timeline: list[str]
class SearchFilters(BaseModel):
    diet: Diet|None=None
    query: str|None=None
    cuisine: str|None=None
    city: str|None=None
    veg_type: Literal["veg","egg","nonveg"]|None=None
    jain_friendly: bool|None=None
    max_price: int|None=Field(None,ge=1)
    min_rating: float=Field(0,ge=0,le=5)
    max_delivery_minutes: int|None=Field(None,ge=1)
    min_spice: int|None=Field(None,ge=1,le=5)
    max_spice: int|None=Field(None,ge=1,le=5)
    allergens: list[str]=Field(default_factory=list)
    limit: int=Field(20,ge=1,le=50)
class AddRequest(BaseModel):
    dish_id: str
    quantity: int=Field(1,ge=0,le=50)
    operation: Literal["add","set","remove","replace"]="add"
    replace_dish_id: str|None=None
    max_total: int|None=Field(None,ge=1)
    reset_cart: bool=False
    constraints: CartPolicy|None=None
class PlaceRequest(BaseModel):
    confirmation_id: str
    confirm_high_value: bool=False
class ChatRequest(BaseModel):
    message: str=Field(min_length=1,max_length=2000)

class GroupCreate(BaseModel):
    title: str=Field("Friends & food",min_length=1,max_length=80)
class GroupJoin(BaseModel):
    invite: str=Field(min_length=24,max_length=100,pattern=r"^[A-Za-z0-9_-]+$")
class GroupItemRequest(BaseModel):
    dish_id: str=Field(min_length=1,max_length=50)
    quantity: int=Field(1,ge=0,le=50)
class GroupContribution(BaseModel):
    dish: Dish
    quantity: int
    subtotal: int
    contributor: str
    mine: bool
class GroupView(BaseModel):
    id: str
    title: str
    city: str
    status: Literal["OPEN","IMPORTED","CLOSED","EXPIRED"]
    expires_at: float
    owner: bool
    participants: int
    items: list[GroupContribution]
    total: int
