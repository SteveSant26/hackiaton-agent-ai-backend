from .agent_routes import agent_router
from .app_info_routes import app_info_router
from .auth_routes import auth_router
from .company_routes import company_router
from .file_routes import file_router
from .user_routes import user_router
from .admin_stats_routes import stats_router

from .risk.analysis_routes import analysis_router
from .risk.weights_routes import weights_router
from .credit_application_routes import router as credit_applications_router
from .company_dashboard_routes import dashboard_router


http_routers = [
    app_info_router,
    user_router,
    auth_router,
    file_router,
    company_router,
    stats_router,
    agent_router,
    analysis_router,
    weights_router,
    credit_applications_router,
    dashboard_router,
]
