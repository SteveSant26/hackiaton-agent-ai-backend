from infrastructure.core import settings


def get_mongo_uri() -> str:
    """Builds the MongoDB connection URI from settings.

    Preference order:
      1) Explicit mongo_uri
      2) Construct from discrete host/port/user/pass
    """
    ds = settings.database_settings
    return ds.mongo_uri
