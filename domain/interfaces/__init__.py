from .base_assembler import BaseAssembler
from .file import IFile
from .password_hasher import IPasswordHasher
from .token_provider import ITokenProvider
from .persistence_mapper import IPersistenceMapper
from .company_scrapper import ICompanyDataSource
from .pdf_handler import IPDFHandler
from .vector_store import IVectorStore
from .document_converter import IDocumentConverter

# Nota: Se removieron las clases BaseUseCase/BasePaginatedUseCase/BaseGetByIdUseCase
# del paquete de dominio para evitar la dependencia del dominio hacia capas
# de aplicación/infrastructure (Clean Architecture). Los casos de uso viven
# únicamente en application.use_cases.

__all__ = [
    "IPasswordHasher",
    "BaseAssembler",
    "IFile",
    "ITokenProvider",
    "IPersistenceMapper",
    "ICompanyDataSource",
    "IPDFHandler",
    "IVectorStore",
    "IDocumentConverter",
]
