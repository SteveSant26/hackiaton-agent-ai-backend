"""Selectores heurísticos para la consulta pública de RUC en SRI.

El frontend es un SPA Angular que puede cambiar IDs dinámicos. Usamos
xpath / localizadores robustos (buscando textos) para reducir fragilidad.
Se documentan alternativas para rápida corrección si cambia la UI.
"""

SRI_SELECTORS = {
    # Entrada RUC (intentar varios patrones). Usado con first() en runtime.
    "ruc_input_candidates": [
        "//input[contains(translate(@placeholder,'ruc','RUC'),'RUC')]",
        "//input[contains(@aria-label,'RUC')]",
        "//input[contains(@formcontrolname,'uc') or contains(@id,'ruc') or contains(@name,'ruc')]",
    ],
    # Botón consultar / buscar.
    "consult_button_candidates": [
        "//button[.//text()[contains(translate(.,'CONSULTAR','consultar'),'consultar')]]",
        "//button[.//text()[contains(translate(.,'BUSCAR','buscar'),'buscar')]]",
    ],
    # Campo resultado (se identifican por label cercano). Se usará estrategia label->sibling.
    "result_label_value_pairs": {
        "business_name": ["RAZÓN SOCIAL", "RAZON SOCIAL"],
        "commercial_name": ["NOMBRE COMERCIAL"],
        "tax_id": ["RUC"],
        "taxpayer_type": ["TIPO DE CONTRIBUYENTE"],
        "accounting_obligation": ["OBLIGADO A LLEVAR CONTABILIDAD"],
        "estado_contribuyente": ["ESTADO DEL CONTRIBUYENTE"],
        "estado_establecimiento": ["ESTADO DEL ESTABLECIMIENTO"],
        "clase_contribuyente": ["CLASE DE CONTRIBUYENTE"],
        "fecha_inicio_actividades": ["FECHA DE INICIO DE ACTIVIDADES"],
        "fecha_actualizacion": ["FECHA DE ACTUALIZACIÓN"],
        "fecha_suspension_definitiva": ["FECHA SUSPENSIÓN DEFINITIVA"],
        "fecha_reinicio_actividades": ["FECHA REINICIO DE ACTIVIDADES"],
    },
    # Nodo contenedor tras consulta (para esperar a que lleguen datos).
    "results_container_hint": "//*[contains(.,'Razón Social') or contains(.,'RAZÓN SOCIAL')][count(.//table)>0 or count(.//div)>3]",
}

__all__ = ["SRI_SELECTORS"]
