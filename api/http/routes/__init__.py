from .app_info_routes import app_info_router
from .auth_routes import auth_router
from .user_routes import user_router
from .file_routes import file_router
from .risk_routes import risk_router
from .risk.analysis_routes import analysis_router

http_routers = [
    app_info_router,
    user_router,
    auth_router,
    file_router,
    risk_router,
    analysis_router,
]
