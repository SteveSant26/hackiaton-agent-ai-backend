from .base_assembler import BaseAssembler
from .company_scrapper import ICompanyDataSource
from .document_converter import IDocumentConverter
from .file import IFile
from .password_hasher import IPasswordHasher
from .pdf_handler import IPDFHandler
from .persistence_mapper import IPersistenceMapper
from .token_provider import ITokenProvider
from .vector_store import IVectorStore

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
