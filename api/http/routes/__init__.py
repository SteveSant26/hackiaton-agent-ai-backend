from .agent_routes import agent_router
from .app_info_routes import app_info_router
from .auth_routes import auth_router
from .company_routes import company_router
from .file_routes import file_router
from .risk.analysis_routes import analysis_router
from .risk.scoring_routes import scoring_router
from .risk.weights_routes import weights_router
from .stt_routes import stt_router
from .user_routes import user_router

http_routers = [
    app_info_router,
    user_router,
    auth_router,
    file_router,
    analysis_router,
    scoring_router,
    weights_router,
    company_router,
    agent_router,
    stt_router,
]
