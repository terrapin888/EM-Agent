import re
from datetime import datetime, timedelta
import dateutil.parser

class DateUtils:
    # Date patterns
    DATE_PATTERNS = [
        r'(\d{4})[./](\d{1,2})[./](\d{1,2})',     # full date, e.g. 2024.12.25
        r'(\d{1,2})/(\d{1,2})',                    # 12/25
        r'(\d{4}-\d{1,2}-\d{1,2})',               # 2024-12-25
        r'(?i)\b(today|tomorrow|day after tomorrow)\b',  # relative day
        r'(?i)\b(next week|this week|week after next)\b',  # relative week
        r'(?i)\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b'  # weekday
    ]
    
    TIME_PATTERNS = [
        r'(\d{1,2}):(\d{2})',                      # 14:30
        r"(?i)(\d{1,2})\s*o'clock",                # hour, e.g. 2 o'clock
        r'(?i)(\d{1,2})\s*(am|pm)\b',              # AM/PM hour, e.g. 10 AM
    ]
    
    @classmethod
    def parse_korean_date(cls, date_str):
        """Convert a Korean date string to datetime"""
        try:
            # Handle relative dates
            today = datetime.now()
            
            date_str_lower = date_str.lower()
            if 'today' in date_str_lower:
                return today
            elif 'day after tomorrow' in date_str_lower:
                return today + timedelta(days=2)
            elif 'tomorrow' in date_str_lower:
                return today + timedelta(days=1)
            elif 'next week' in date_str_lower:
                return today + timedelta(days=7)
            
            # Handle numeric dates
            korean_date_match = re.search(r'(?:(\d{4})[./-])?(\d{1,2})[./-](\d{1,2})', date_str)
            if korean_date_match:
                year = korean_date_match.group(1) or today.year
                month = int(korean_date_match.group(2))
                day = int(korean_date_match.group(3))
                return datetime(int(year), month, day)
            
            # Try other formats too
            return dateutil.parser.parse(date_str, fuzzy=True)
            
        except Exception as e:
            return None
    
    @classmethod
    def parse_korean_time(cls, time_str):
        """Parse a Korean time string"""
        try:
            # Handle AM/PM
            ampm_match = re.search(r'(\d{1,2})\s*(am|pm)\b', time_str, re.IGNORECASE)
            if ampm_match:
                hour = int(ampm_match.group(1))
                if ampm_match.group(2).lower() == 'pm' and hour != 12:
                    hour += 12
                return f"{hour:02d}:00"
            
            # 24-hour format
            time_match = re.search(r'(\d{1,2}):(\d{2})', time_str)
            if time_match:
                return f"{int(time_match.group(1)):02d}:{time_match.group(2)}"
            
            return None
            
        except Exception as e:
            return None
    
    @classmethod
    def extract_dates_from_text(cls, text):
        """Extract dates from text"""
        dates = []
        
        for pattern in cls.DATE_PATTERNS:
            matches = re.finditer(pattern, text)
            for match in matches:
                try:
                    date_str = match.group(0)
                    parsed_date = cls.parse_korean_date(date_str)
                    
                    if parsed_date:
                        dates.append({
                            'original_text': date_str,
                            'parsed_date': parsed_date.isoformat(),
                            'confidence': 0.8
                        })
                except Exception:
                    continue
        
        return dates
    
    @classmethod
    def extract_times_from_text(cls, text):
        """Extract times from text"""  
        times = []
        
        for pattern in cls.TIME_PATTERNS:
            matches = re.finditer(pattern, text)
            for match in matches:
                try:
                    time_str = match.group(0)
                    parsed_time = cls.parse_korean_time(time_str)
                    
                    if parsed_time:
                        times.append({
                            'original_text': time_str,
                            'parsed_time': parsed_time,
                            'confidence': 0.8
                        })
                except Exception:
                    continue
        
        return times
    
    @staticmethod
    def format_date_korean(date_obj):
        """Format datetime in Korean format"""
        if not date_obj:
            return ""
        
        weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
        weekday = weekdays[date_obj.weekday()]
        
        return f"{date_obj.year}-{date_obj.month:02d}-{date_obj.day:02d} ({weekday})"
    
    @staticmethod
    def days_until(target_date):
        """Calculate days remaining until target date"""
        if isinstance(target_date, str):
            try:
                target_date = datetime.fromisoformat(target_date.replace('Z', '+00:00')).replace(tzinfo=None)
            except:
                return None
        
        if not isinstance(target_date, datetime):
            return None
        
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        target = target_date.replace(hour=0, minute=0, second=0, microsecond=0)
        
        return (target - today).days
