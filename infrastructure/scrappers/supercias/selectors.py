SUPERCIAS_SELECTORS = {
    # --- Página de búsqueda ---
    "ruc_label": "//label[normalize-space()='R.U.C.']",
    # El radio no usa id fijo: lo resolvemos desde el label (@for) con un helper (ver abajo)
    "ruc_radio": None,

    "ruc_input": (
        "//input[(contains(@class,'ui-autocomplete-input') or contains(@role,'textbox'))"
        " and (contains(translate(@placeholder,'uc','UC'),'R.U.C')"
        "      or contains(translate(@aria-label,'uc','UC'),'R.U.C')"
        "      or contains(@name,':parametroBusqueda'))]"
    ),

    "autocomplete_panel": "//*[contains(@class,'ui-autocomplete-panel') and not(contains(@style,'display: none'))]",
    "company_selected_panel": "//*[contains(@id,'panelCompaniaSeleccionada') or contains(@class,'panelCompaniaSeleccionada')]",
    "captcha_image": "//*[contains(@id,'captcha') and (self::img or contains(@class,'captcha'))]",
    "captcha_input": "//input[contains(@id,'captcha') and not(contains(@type,'hidden'))]",
    "consult_buttons": "//button[.//*[normalize-space()='Consultar'] or contains(@id,'btnConsultar')]",
    "overlay_mask": "//*[contains(@class,'ui-widget-overlay') and contains(@class,'ui-dialog-mask')]",
    "messages": "//*[contains(@class,'ui-messages-error') or contains(@class,'ui-messages-warn')]",

    # --- Página de resultados ---
    # Importante: quitamos /text() y /@value para permitir que Playwright obtenga el elemento
    "business_name": "//div[contains(@style,'font-size:20px') and contains(@style,'color:white')]",
    "legal_status": "//label[normalize-space()='Situación legal:']/following::textarea[1]",
    "ciiu": "//label[normalize-space()='CIIU actividad principal:']/following::textarea[1]",
    "company_type": "//label[normalize-space()='Tipo de compañía:']/following::textarea[1]",
    "incorporation_date": "//label[normalize-space()='Fecha de constitución:']/following::input[1]",

    # Dirección
    "address_street": "//label[normalize-space()='Calle:']/following::input[1]",
    "address_number": "//label[normalize-space()='Número:']/following::input[1]",
    "address_province": "//label[normalize-space()='Provincia:']/following::input[1]",

    # Administradores
    "representative_button": "//a[.//span[normalize-space()='Administradores actuales']]",
    "representative_name": "//*[contains(@id,'tblAdministradoresActuales_data')]/tr[1]/td[4]",

    # Info adicional (todos son inputs)
    "is_state_supplier": "//label[contains(normalize-space(),'proveedora de bienes')]/following::input[1]",
    "offers_remittances": "//label[contains(normalize-space(),'remesas')]/following::input[1]",
    "sells_on_credit": "//label[contains(normalize-space(),'vende a crédito')]/following::input[1]",
    "belongs_to_mv": "//label[contains(normalize-space(),'Pertenece a MV')]/following::input[1]",
    "is_public_interest": "//label[contains(normalize-space(),'interés público')]/following::input[1]",
    "is_bic": "//label[contains(normalize-space(),'compañía BIC')]/following::input[1]",
    "bic_since_year": "//label[contains(normalize-space(),'Año desde que es una compañía BIC')]/following::input[1]",
    "bic_impact_areas": "//label[contains(normalize-space(),'Areas impacto BIC')]/following::input[1]",
    "judicial_disposition": "//label[contains(normalize-space(),'Disposición judicial')]/following::input[1]",
    "last_corp_update_at": "//label[contains(normalize-space(),'última actualización societaria')]/following::input[1]",
    "is_foreign_domiciled": "//label[contains(normalize-space(),'extranjera domiciliada')]/following::input[1]",
}
