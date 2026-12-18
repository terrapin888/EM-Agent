import re
from email.header import decode_header

class TextUtils:
    @staticmethod
    def decode_email_header(raw_header):
        """Decode email header"""
        try:
            decoded_parts = decode_header(raw_header)
            if decoded_parts and decoded_parts[0]:
                decoded_header = decoded_parts[0]
                if isinstance(decoded_header[0], bytes):
                    encoding = decoded_header[1] or 'utf-8'
                    try:
                        return decoded_header[0].decode(encoding)
                    except (UnicodeDecodeError, LookupError):
                        # Try multiple encodings
                        for fallback_encoding in ['utf-8', 'latin-1', 'cp949', 'euc-kr']:
                            try:
                                return decoded_header[0].decode(fallback_encoding)
                            except (UnicodeDecodeError, LookupError):
                                continue
                        return decoded_header[0].decode('utf-8', errors='ignore')
                else:
                    return str(decoded_header[0])
            return "(No subject)"
        except Exception:
            return raw_header if raw_header else "(No subject)"
    
    @staticmethod
    def clean_text(text, max_length=None):
        """Clean up text"""
        if not text:
            return ""
        
        # Remove unnecessary whitespace
        text = re.sub(r'\s+', ' ', text.strip())
        
        # Length limit
        if max_length and len(text) > max_length:
            text = text[:max_length] + "..."
        
        return text
    
    @staticmethod
    def extract_email_addresses(text):
        """Extract email addresses from text"""
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        return re.findall(email_pattern, text)
    
    @staticmethod
    def is_korean_text(text):
        """Check whether text is Korean"""
        korean_chars = re.findall(r'[\uac00-\ud7a3]', text)
        return len(korean_chars) > 0
    
    @staticmethod
    def truncate_text(text, max_length, suffix="..."):
        """Truncate text"""
        if len(text) <= max_length:
            return text
        return text[:max_length-len(suffix)] + suffix

    @staticmethod
    def clean_email_body(body, max_chars=4000):
        """Strip reply quote chains, standard mobile/email signatures, and confidentiality disclaimers."""
        if not body or not isinstance(body, str):
            return ""

        text = body.replace("\r\n", "\n").replace("\r", "\n")

        # Cut off standard reply dividers
        quote_markers = [
            re.compile(r"^\s*-{2,}\s*Original Message\s*-{2,}\s*$", re.IGNORECASE | re.MULTILINE),
            re.compile(r"^\s*On .+ wrote:\s*$", re.IGNORECASE | re.MULTILINE),
            re.compile(r"^\s*From:\s+.+\n\s*Sent:\s+.+$", re.IGNORECASE | re.MULTILINE),
        ]
        for marker in quote_markers:
            m = marker.search(text)
            if m and m.start() > 0:
                text = text[:m.start()]

        # Strip '>' quoted lines and trailing standard signature / disclaimer blocks
        lines = []
        sig_pattern = re.compile(
            r"^\s*(--\s*$|Sent from my (iPhone|iPad|Android|Galaxy)|"
            r"(Best|Kind|Warm)\s+regards,?\s*$|Sincerely,?\s*$|"
            r"CONFIDENTIALITY NOTICE:|This email and any attachments are confidential)",
            re.IGNORECASE,
        )
        for line in text.splitlines():
            if line.lstrip().startswith(">"):
                continue
            if sig_pattern.match(line):
                break
            lines.append(line)

        cleaned = "\n".join(lines).strip()
        # Fall back to trimmed original if stripping removed everything
        if not cleaned:
            cleaned = body.strip()
        if max_chars and len(cleaned) > max_chars:
            cleaned = cleaned[:max_chars].rstrip()
        return cleaned