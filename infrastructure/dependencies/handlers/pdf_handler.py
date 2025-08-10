from infrastructure.handlers.file_handlers import (DocxFileHandler,
                                                   ImageFileHandler,
                                                   PDFHandler, PptxFileHandler,
                                                   XlsxFileHandler)


def get_pdf_handler() -> PDFHandler:
    return PDFHandler()


def get_image_handler() -> ImageFileHandler:
    return ImageFileHandler()


def get_docx_handler() -> DocxFileHandler:
    return DocxFileHandler()


def get_pptx_handler() -> PptxFileHandler:
    return PptxFileHandler()


def get_xlsx_handler() -> XlsxFileHandler:
    return XlsxFileHandler()
