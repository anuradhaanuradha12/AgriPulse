from flask_jwt_extended import get_jwt, get_jwt_identity
from db import get_db
from utils import to_oid


def current_user():
    uid = to_oid(get_jwt_identity())
    return get_db().users.find_one({"_id": uid}) if uid else None


def current_role():
    return get_jwt().get("role")


def is_admin():
    return current_role() == "admin"


def is_staff():
    """Roles that support farmers rather than run a farm themselves."""
    return current_role() in ("admin", "agronomist", "government")


def own_farm_or_404(farm_id):
    """Farm must belong to the caller (farmers only); staff do not get blanket access here."""
    oid = to_oid(farm_id)
    if not oid:
        return None
    farm = get_db().farms.find_one({"_id": oid, "farmer_id": to_oid(get_jwt_identity())})
    return farm


def farm_for_request(farm_id):
    """Return the farm if the caller owns it (or is admin), else None."""
    oid = to_oid(farm_id)
    if not oid:
        return None
    farm = get_db().farms.find_one({"_id": oid})
    if not farm:
        return None
    if is_admin() or str(farm.get("farmer_id")) == get_jwt_identity():
        return farm
    return None


def default_farm_for_user(user_id):
    return get_db().farms.find_one({"farmer_id": to_oid(user_id)}, sort=[("created_at", 1)])
