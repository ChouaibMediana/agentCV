from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from agentcv.config.logging import get_logger

logger = get_logger(__name__)


class WeasyPrintPDFGenerator:
    def __init__(self, templates_dir: str | Path = "templates") -> None:
        self.templates_dir = Path(templates_dir)
        self.env = Environment(
            loader=FileSystemLoader(str(self.templates_dir)),
            autoescape=select_autoescape(["html", "xml"]),
        )

    def _md_to_html(self, markdown: str, title: str) -> str:
        # Lightweight markdown → HTML (headings, bold, paragraphs, lists)
        lines = markdown.splitlines()
        html_parts: list[str] = []
        in_list = False
        for line in lines:
            if line.startswith("# "):
                if in_list:
                    html_parts.append("</ul>")
                    in_list = False
                html_parts.append(f"<h1>{line[2:]}</h1>")
            elif line.startswith("## "):
                if in_list:
                    html_parts.append("</ul>")
                    in_list = False
                html_parts.append(f"<h2>{line[3:]}</h2>")
            elif line.startswith("### "):
                if in_list:
                    html_parts.append("</ul>")
                    in_list = False
                html_parts.append(f"<h3>{line[4:]}</h3>")
            elif line.startswith("- "):
                if not in_list:
                    html_parts.append("<ul>")
                    in_list = True
                html_parts.append(f"<li>{self._inline(line[2:])}</li>")
            elif not line.strip():
                if in_list:
                    html_parts.append("</ul>")
                    in_list = False
            else:
                if in_list:
                    html_parts.append("</ul>")
                    in_list = False
                html_parts.append(f"<p>{self._inline(line)}</p>")
        if in_list:
            html_parts.append("</ul>")
        body = "\n".join(html_parts)
        try:
            template = self.env.get_template("document.html")
            return template.render(title=title, body=body)
        except Exception:  # noqa: BLE001
            return (
                f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{title}</title>"
                f"<style>body{{font-family:DejaVu Sans,sans-serif;margin:40px;color:#111}}"
                f"h1{{font-size:22px}}h2{{font-size:16px;margin-top:18px;border-bottom:1px solid #ddd}}"
                f"p,li{{font-size:11px;line-height:1.45}}</style></head>"
                f"<body>{body}</body></html>"
            )

    @staticmethod
    def _inline(text: str) -> str:
        text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        text = re_sub_bold(text)
        return text

    def render_cv(self, markdown: str, output_path: str) -> str:
        return self._render(markdown, output_path, "CV")

    def render_cover_letter(self, markdown: str, output_path: str) -> str:
        return self._render(markdown, output_path, "Cover Letter")

    def _render(self, markdown: str, output_path: str, title: str) -> str:
        html = self._md_to_html(markdown, title)
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            from weasyprint import HTML

            HTML(string=html).write_pdf(str(path))
        except Exception as exc:  # noqa: BLE001
            logger.warning("weasyprint_failed_fallback_text", error=str(exc))
            # ATS-friendly text PDF via PyMuPDF
            import fitz

            doc = fitz.open()
            page = doc.new_page()
            page.insert_text((50, 50), markdown[:5000], fontsize=10)
            doc.save(str(path))
            doc.close()
        self._validate_extractable(str(path))
        return str(path)

    @staticmethod
    def _validate_extractable(path: str) -> None:
        try:
            import fitz

            doc = fitz.open(path)
            text = "".join(page.get_text() for page in doc)
            doc.close()
            if len(text.strip()) < 10:
                logger.warning("pdf_low_extractable_text", path=path)
        except Exception as exc:  # noqa: BLE001
            logger.warning("pdf_validation_failed", error=str(exc))


def re_sub_bold(text: str) -> str:
    import re

    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
