from application.mappers.auth.login_assembler import LoginResponseAssembler




def get_login_assembler() -> LoginResponseAssembler:
    """
    Proveedor para el ensamblador de respuesta de login.

    Returns:
        LoginResponseAssembler: Ensambla LoginResponseDTO a partir de UserEntity y TokenData
    """
    return LoginResponseAssembler()


# Exportar todos los proveedores
__all__ = [
    "get_login_assembler",
]
