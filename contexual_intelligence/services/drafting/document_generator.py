"""
Document Generator Service

Generates PDF and DOCX documents from drafted legal content.
Supports generating complete SPA documents from clauses and sections.
"""

from typing import Dict, List, Any, Optional
from pathlib import Path
from datetime import datetime
import logging
import re

try:
    from docx import Document
    from docx.shared import Inches, Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False
    logging.warning("python-docx not available. DOCX generation will be disabled.")

try:
    from reportlab.lib.pagesizes import letter, A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
    from reportlab.lib.enums import TA_JUSTIFY, TA_CENTER, TA_LEFT
    from reportlab.lib.colors import RGBColor
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False
    logging.warning("reportlab not available. PDF generation will be disabled.")

logger = logging.getLogger(__name__)


class DocumentGenerator:
    """
    Generates PDF and DOCX documents from legal content.
    
    Supports:
    - Complete SPA documents
    - Individual sections (indemnity, representations, etc.)
    - Formatted legal text with proper styling
    """
    
    def __init__(self):
        """Initialize Document Generator."""
        if not DOCX_AVAILABLE and not PDF_AVAILABLE:
            logger.warning("Neither python-docx nor reportlab available. Document generation limited.")
    
    def generate_spa_document(
        self,
        content: Dict[str, Any],
        output_path: str,
        format: str = "docx"
    ) -> str:
        """
        Generate a complete SPA document from content dictionary.
        
        Args:
            content: Dictionary containing:
                - title: Document title
                - parties: List of party information
                - sections: List of section dictionaries with:
                    - title: Section title
                    - content: Section text (markdown or plain text)
                - metadata: Optional metadata
            output_path: Path where document should be saved
            format: Output format ("docx" or "pdf")
        
        Returns:
            Path to generated document
        """
        logger.info(f"Generating SPA document: {output_path} (format: {format})")
        
        if format.lower() == "docx":
            if not DOCX_AVAILABLE:
                raise ImportError("python-docx not available. Install with: pip install python-docx")
            return self._generate_docx(content, output_path)
        elif format.lower() == "pdf":
            if not PDF_AVAILABLE:
                raise ImportError("reportlab not available. Install with: pip install reportlab")
            return self._generate_pdf(content, output_path)
        else:
            raise ValueError(f"Unsupported format: {format}. Use 'docx' or 'pdf'")
    
    def _generate_docx(self, content: Dict[str, Any], output_path: str) -> str:
        """Generate DOCX document."""
        doc = Document()
        
        # Set document margins
        sections = doc.sections
        for section in sections:
            section.top_margin = Inches(1)
            section.bottom_margin = Inches(1)
            section.left_margin = Inches(1)
            section.right_margin = Inches(1)
        
        # Title
        title = content.get("title", "Stock Purchase Agreement")
        title_para = doc.add_heading(title, level=0)
        title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        # Add spacing
        doc.add_paragraph()
        
        # Parties section
        if "parties" in content:
            doc.add_heading("Parties", level=1)
            for party in content["parties"]:
                party_text = party.get("name", "")
                if party.get("role"):
                    party_text += f" ({party['role']})"
                doc.add_paragraph(party_text, style='List Bullet')
            doc.add_paragraph()
        
        # Date
        date_text = content.get("date", datetime.now().strftime("%B %d, %Y"))
        date_para = doc.add_paragraph(f"Date: {date_text}")
        date_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        doc.add_paragraph()
        
        # Sections
        sections = content.get("sections", [])
        for i, section in enumerate(sections, 1):
            section_title = section.get("title", f"Section {i}")
            section_content = section.get("content", "")
            
            # Add section heading
            doc.add_heading(section_title, level=1)
            
            # Parse and add content (handle markdown-style formatting)
            self._add_formatted_content_docx(doc, section_content)
            
            # Add spacing between sections
            if i < len(sections):
                doc.add_paragraph()
        
        # Save document
        output_file = Path(output_path)
        if not output_file.suffix:
            output_file = output_file.with_suffix('.docx')
        
        doc.save(str(output_file))
        logger.info(f"✅ DOCX document saved: {output_file}")
        return str(output_file)
    
    def _add_formatted_content_docx(self, doc: Document, content: str):
        """Add formatted content to DOCX document, handling markdown-style formatting."""
        # Split content into paragraphs
        paragraphs = content.split('\n\n')
        
        for para_text in paragraphs:
            para_text = para_text.strip()
            if not para_text:
                continue
            
            # Check for headings
            if para_text.startswith('##'):
                # Level 2 heading
                heading_text = para_text.replace('##', '').strip()
                doc.add_heading(heading_text, level=2)
            elif para_text.startswith('###'):
                # Level 3 heading
                heading_text = para_text.replace('###', '').strip()
                doc.add_heading(heading_text, level=3)
            elif para_text.startswith('#'):
                # Level 1 heading
                heading_text = para_text.replace('#', '').strip()
                doc.add_heading(heading_text, level=1)
            elif para_text.startswith('- ') or para_text.startswith('* '):
                # Bullet list
                items = re.split(r'\n(?=[-*])', para_text)
                for item in items:
                    item_text = re.sub(r'^[-*]\s+', '', item.strip())
                    if item_text:
                        doc.add_paragraph(item_text, style='List Bullet')
            elif para_text.startswith(tuple(f'{i}.' for i in range(1, 100))):
                # Numbered list
                items = re.split(r'\n(?=\d+\.)', para_text)
                for item in items:
                    item_text = re.sub(r'^\d+\.\s+', '', item.strip())
                    if item_text:
                        doc.add_paragraph(item_text, style='List Number')
            else:
                # Regular paragraph
                # Handle bold and italic
                para = doc.add_paragraph()
                self._add_formatted_text_docx(para, para_text)
    
    def _add_formatted_text_docx(self, para, text: str):
        """Add text with formatting (bold, italic) to paragraph."""
        # Simple markdown parsing for bold and italic
        parts = re.split(r'(\*\*.*?\*\*|\*.*?\*)', text)
        
        for part in parts:
            if part.startswith('**') and part.endswith('**'):
                # Bold
                run = para.add_run(part[2:-2])
                run.bold = True
            elif part.startswith('*') and part.endswith('*'):
                # Italic
                run = para.add_run(part[1:-1])
                run.italic = True
            else:
                # Regular text
                para.add_run(part)
    
    def _generate_pdf(self, content: Dict[str, Any], output_path: str) -> str:
        """Generate PDF document."""
        output_file = Path(output_path)
        if not output_file.suffix:
            output_file = output_file.with_suffix('.pdf')
        
        doc = SimpleDocTemplate(str(output_file), pagesize=letter,
                              rightMargin=72, leftMargin=72,
                              topMargin=72, bottomMargin=18)
        
        # Container for the 'Flowable' objects
        elements = []
        
        # Define styles
        styles = getSampleStyleSheet()
        
        # Title style
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=18,
            textColor=RGBColor(0, 0, 0),
            spaceAfter=30,
            alignment=TA_CENTER
        )
        
        # Add title
        title = content.get("title", "Stock Purchase Agreement")
        elements.append(Paragraph(title, title_style))
        elements.append(Spacer(1, 0.2*inch))
        
        # Parties
        if "parties" in content:
            elements.append(Paragraph("Parties", styles['Heading2']))
            for party in content["parties"]:
                party_text = party.get("name", "")
                if party.get("role"):
                    party_text += f" ({party['role']})"
                elements.append(Paragraph(f"• {party_text}", styles['Normal']))
            elements.append(Spacer(1, 0.2*inch))
        
        # Date
        date_text = content.get("date", datetime.now().strftime("%B %d, %Y"))
        date_para = Paragraph(f"Date: {date_text}", styles['Normal'])
        elements.append(date_para)
        elements.append(Spacer(1, 0.3*inch))
        
        # Sections
        sections = content.get("sections", [])
        for i, section in enumerate(sections, 1):
            section_title = section.get("title", f"Section {i}")
            section_content = section.get("content", "")
            
            # Section heading
            elements.append(Paragraph(section_title, styles['Heading1']))
            elements.append(Spacer(1, 0.1*inch))
            
            # Section content
            self._add_formatted_content_pdf(elements, section_content, styles)
            
            # Page break between major sections (except last)
            if i < len(sections):
                elements.append(Spacer(1, 0.2*inch))
        
        # Build PDF
        doc.build(elements)
        logger.info(f"✅ PDF document saved: {output_file}")
        return str(output_file)
    
    def _add_formatted_content_pdf(self, elements: List, content: str, styles):
        """Add formatted content to PDF."""
        paragraphs = content.split('\n\n')
        
        for para_text in paragraphs:
            para_text = para_text.strip()
            if not para_text:
                continue
            
            # Handle headings
            if para_text.startswith('##'):
                heading_text = para_text.replace('##', '').strip()
                elements.append(Paragraph(heading_text, styles['Heading2']))
                elements.append(Spacer(1, 0.1*inch))
            elif para_text.startswith('###'):
                heading_text = para_text.replace('###', '').strip()
                elements.append(Paragraph(heading_text, styles['Heading3']))
                elements.append(Spacer(1, 0.05*inch))
            elif para_text.startswith('#'):
                heading_text = para_text.replace('#', '').strip()
                elements.append(Paragraph(heading_text, styles['Heading1']))
                elements.append(Spacer(1, 0.1*inch))
            elif para_text.startswith('- ') or para_text.startswith('* '):
                # Bullet list
                items = re.split(r'\n(?=[-*])', para_text)
                for item in items:
                    item_text = re.sub(r'^[-*]\s+', '', item.strip())
                    if item_text:
                        # Remove markdown formatting for PDF
                        item_text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', item_text)
                        item_text = re.sub(r'\*(.*?)\*', r'<i>\1</i>', item_text)
                        elements.append(Paragraph(f"• {item_text}", styles['Normal']))
                elements.append(Spacer(1, 0.05*inch))
            else:
                # Regular paragraph
                # Clean markdown formatting
                para_text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', para_text)
                para_text = re.sub(r'\*(.*?)\*', r'<i>\1</i>', para_text)
                elements.append(Paragraph(para_text, styles['Normal']))
                elements.append(Spacer(1, 0.1*inch))

