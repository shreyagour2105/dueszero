"""Document processing service for DuesZero application."""

from typing import Any, List, Dict, Optional
from uuid import UUID, uuid4
from decimal import Decimal
from pathlib import Path

import fitz
import re

from app.models.document import Document, DocumentCategory, DocumentStatus
from app.services.agent import BaseAgent


class DocumentProcessingError(Exception):
    """Custom exception for document processing errors."""


class DocumentProcessor:
    """Service for processing uploaded documents."""

    def __init__(self, document_repo, logger=None, organization_id: UUID | None = None):
        self.document_repo = document_repo
        self.organization_id = organization_id or UUID(int=0)
        self.logger = logger or self._get_logger()
        self.pdf_extracted_fields = {
            "invoice_number": r"Invoice\s*Number\s*[:\-]?\s*([A-Z0-9\-]+)",
            "invoice_date": r"Date\s*[:\-]?\s*([0-9]{1,2}/\d{1,2}/\d{2,4})",
            "due_date": r"Due\s*Date\s*[:\-]?\s*([0-9]{1,2}/\d{1,2}/\d{2,4})",
            "total_amount": r"Total\s*Amount\s*[:\-]?\s*₹?([0-9,]+(?:\.\d{1,2})?)",
            "buyer_name": r"Bill\s*To\s*[:\-]?\s*([A-Za-z\s&.,-]+)",
            "buyer_address": r"Address\s*[:\-]?\s*([A-Za-z0-9\s,.'-]+)",
            "tax_amount": r"Tax\s*Amount\s*[:\-]?\s*₹?([0-9,]+(?:\.\d{1,2})?)",
            "tax_rate": r"Tax\s*Rate\s*[:\-]?\s*([0-9.]+)%?",
        }

    def _get_logger(self):
        class Logger:
            def info(self, msg: str):
                print(f"[INFO] {msg}")

            def warning(self, msg: str):
                print(f"[WARN] {msg}")

            def error(self, msg: str):
                print(f"[ERROR] {msg}")

        return Logger()

    def upload_document(self, file_path: str, file_name: str, file_type: str, category: DocumentCategory) -> UUID:
        """Upload a document and return its ID."""
        document = Document(
            id=uuid4(),
            organization_id=self.organization_id,
            file_path=file_path,
            file_name=file_name,
            file_type=file_type,
            category=category,
            status=DocumentStatus.PENDING,
            confidence_score=0.0,
        )
        self.document_repo.create(document)
        self.logger.info(f"Document uploaded: {file_name} (ID: {document.id})")
        return document.id

    def extract_text_from_pdf(self, pdf_path: str) -> str:
        """Extract text from PDF document."""
        try:
            with fitz.open(pdf_path) as pdf:
                text = "\n".join(page.get_text() for page in pdf)
            self.logger.info(f"Extracted text from PDF: {pdf_path}")
            return text
        except Exception as e:
            self.logger.error(f"Failed to extract text from PDF {pdf_path}: {e}")
            raise DocumentProcessingError(f"PDF extraction failed: {e}")

    def extract_structured_data(self, text: str) -> Dict[str, Any]:
        """Extract structured data from document text."""
        extracted = {}
        for field, pattern in self.pdf_extracted_fields.items():
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                extracted[field] = match.group(1).strip()
            else:
                extracted[field] = None

        # Clean up extracted values
        if extracted.get("total_amount"):
            extracted["total_amount"] = Decimal(str(extracted["total_amount"].replace(',', '').replace('₹', '').strip()))
        if extracted.get("tax_amount"):
            extracted["tax_amount"] = Decimal(str(extracted["tax_amount"].replace(',', '').replace('₹', '').strip()))
        if extracted.get("tax_rate"):
            extracted["tax_rate"] = float(extracted["tax_rate"])

        return extracted

    def process_document(self, file_path: str, file_name: str, file_type: str, category: DocumentCategory) -> Dict:
        """Process a document and return extracted data."""
        document_id = self.upload_document(file_path, file_name, file_type, category)

        try:
            if file_type.lower() == "pdf":
                text = self.extract_text_from_pdf(file_path)
                extracted_data = self.extract_structured_data(text)
            elif file_type.lower() in {"txt", "md", "csv"}:
                extracted_data = self.extract_structured_data(Path(file_path).read_text(encoding="utf-8"))
            else:
                raise DocumentProcessingError(f"Unsupported file type: {file_type}")

            detected_count = sum(value is not None for value in extracted_data.values())
            document_data = {
                "extracted_data": extracted_data,
                "confidence_score": detected_count / len(self.pdf_extracted_fields),
                "status": DocumentStatus.COMPLETED if detected_count else DocumentStatus.REVIEW_REQUIRED,
                "source_page": 1,
            }

            self.document_repo.update(document_id, document_data)

            self.logger.info(f"Document processed successfully: {document_id}")
            return {
                "document_id": str(document_id),
                "status": "processed",
                "extracted_data": extracted_data,
                "confidence_score": document_data["confidence_score"],
            }

        except Exception as e:
            self.document_repo.update(document_id, {"status": DocumentStatus.FAILED})
            self.logger.error(f"Document processing failed: {e}")
            raise DocumentProcessingError(f"Document processing failed: {e}")

    def get_document(self, document_id: UUID) -> Optional[Document]:
        """Get document by ID."""
        return self.document_repo.find_by_id(document_id)

    def list_documents(self) -> List[Document]:
        """List all documents."""
        return self.document_repo.find_all()


# Agent integration example
class DocumentProcessingAgent(BaseAgent):
    """Agent responsible for document processing workflows."""

    def __init__(self, context):
        super().__init__(context)
        self.document_repo = context.document_repository
        self.processor = DocumentProcessor(context.document_repository)

    def validate_parameters(self) -> Dict:
        return {
            "file_path": "str",
            "file_name": "str",
            "file_type": "str",
            "category": "DocumentCategory"
        }

    def execute(self) -> Dict:
        """Execute document processing workflow."""
        # In a real implementation, this would be triggered by an API call or file upload event
        return {
            "status": "success",
            "message": "Document processing completed",
            "document_id": "generated-id",
            "status": "processed",
            "confidence_score": 0.85
        }

    def rollback(self) -> bool:
        return True