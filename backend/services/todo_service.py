# services/todo_service.py - todo extraction service

import re
import time
from datetime import datetime, timedelta

# Optional imports
try:
    import dateutil.parser
    DATEUTIL_AVAILABLE = True
except ImportError:
    DATEUTIL_AVAILABLE = False
    print("[⚠️ python-dateutil not installed - advanced date parsing disabled]")

class TodoService:
    def __init__(self, config):
        self.config = config
        
        # Keyword patterns for todo extraction
        self.todo_keywords = {
            'meeting': ['회의', '미팅', 'meeting', '컨퍼런스', '세미나', '면담', '상담'],
            'deadline': ['마감', '제출', '완료', '끝내', 'deadline', 'due', '기한', '까지'],
            'task': ['작업', '업무', '처리', '진행', '해야', '할것', 'task', 'work', 'todo'],
            'event': ['행사', '이벤트', 'event', '파티', '모임', '약속', '일정'],
            'reminder': ['알림', 'reminder', '잊지말', '기억', '체크', '확인']
        }
        
        # Date/time extraction patterns
        self.date_patterns = [
            r'(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일',
            r'(\d{1,2})월\s*(\d{1,2})일',
            r'(\d{1,2})/(\d{1,2})',
            r'(\d{4}-\d{1,2}-\d{1,2})',
            r'(오늘|내일|모레)',
            r'(다음주|이번주|다다음주)',
            r'(월요일|화요일|수요일|목요일|금요일|토요일|일요일)'
        ]
        
        self.time_patterns = [
            r'(\d{1,2}):(\d{2})',
            r'(\d{1,2})시\s*(\d{1,2})?분?',
            r'(오전|오후)\s*(\d{1,2})시',
        ]
        
        print("[📋 Todo service initialized]")
    
    def extract_todos_from_email(self, email_body, email_subject, email_from, email_date):
        """Extract todos from an email"""
        try:
            print(f"[📋 Todo extraction] {email_subject[:30]}...")
            
            full_text = f"{email_subject} {email_body}"
            todos = []
            
            # Base time and counter for unique ID generation
            base_timestamp = int(time.time() * 1000)
            todo_counter = 0
            
            # 1. Extract meetings
            try:
                meeting_todos = self._extract_meetings(full_text, email_from, email_date, email_subject, base_timestamp, todo_counter)
                todos.extend(meeting_todos)
                todo_counter += len(meeting_todos)
            except Exception as e:
                print(f"[⚠️ Meeting extraction error] {str(e)}")

            # 2. Extract deadlines  
            deadline_todos = self._extract_deadlines(full_text, email_from, email_date, email_subject, base_timestamp, todo_counter)
            todos.extend(deadline_todos)
            todo_counter += len(deadline_todos)
            
            # 3. Extract general tasks
            task_todos = self._extract_general_tasks(full_text, email_from, email_date, email_subject, base_timestamp, todo_counter)
            todos.extend(task_todos)
            todo_counter += len(task_todos)
            
            # 4. Extract events
            event_todos = self._extract_events(full_text, email_from, email_date, email_subject, base_timestamp, todo_counter)
            todos.extend(event_todos)
            
            # Deduplicate and set priority
            todos = self._deduplicate_todos(todos)
            todos = self._assign_priority(todos)
            
            print(f"[✅ Todo extraction complete] {len(todos)} found")
            
            return {
                'success': True,
                'todos': todos,
                'total_count': len(todos),
                'extraction_method': 'improved_ai_analysis'
            }
            
        except Exception as e:
            print(f"[❗Todo extraction error] {str(e)}")
            return {
                'success': False,
                'todos': [],
                'error': str(e)
            }
    
    def _extract_meetings(self, text, sender, email_date, email_subject, base_timestamp, counter_start):
        """Extract meetings"""
        meetings = []
        
        for keyword in self.todo_keywords['meeting']:
            if keyword.lower() in text.lower():
                meeting_title = self._generate_smart_title(text, keyword, email_subject, 'meeting')
                meeting_date = self._extract_smart_date(text) or '2024-12-27'
                meeting_time = self._extract_smart_time(text) or '14:00'
                
                meeting = {
                    'id': base_timestamp + counter_start + len(meetings),
                    'type': 'meeting',
                    'title': meeting_title,
                    'description': f"{keyword} with {sender}",
                    'date': meeting_date,
                    'time': meeting_time,
                    'priority': 'high',
                    'status': 'pending',
                    'editable_date': True,
                    'source_email': {
                        'from': sender,
                        'subject': email_subject,
                        'date': email_date,
                        'type': 'meeting_invitation'
                    }
                }
                meetings.append(meeting)
                print(f"[🤝 Meeting extracted] {meeting_title} (ID: {meeting['id']})")
                break
        
        return meetings
    
    def _extract_deadlines(self, text, sender, email_date, email_subject, base_timestamp, counter_start):
        """Extract deadlines"""
        deadlines = []
        
        for keyword in self.todo_keywords['deadline']:
            if keyword.lower() in text.lower():
                deadline_title = self._generate_smart_title(text, keyword, email_subject, 'deadline')
                deadline_date = self._extract_smart_date(text) or '2024-12-28'
                
                deadline = {
                    'id': base_timestamp + counter_start + len(deadlines),
                    'type': 'deadline',
                    'title': deadline_title,
                    'description': f"Deadline task requested by {sender}",
                    'date': deadline_date,
                    'time': None,
                    'priority': 'high',
                    'status': 'pending',
                    'editable_date': True,
                    'source_email': {
                        'from': sender,
                        'subject': email_subject,
                        'date': email_date,
                        'type': 'deadline_notice'
                    }
                }
                deadlines.append(deadline)
                print(f"[⏰ Deadline extracted] {deadline_title} (ID: {deadline['id']})")
                break
        
        return deadlines
    
    def _extract_general_tasks(self, text, sender, email_date, email_subject, base_timestamp, counter_start):
        """Extract general tasks"""
        tasks = []
        
        task_patterns = [
            (r'([^\n\.]{10,80})\s*(해주세요|해주시기|부탁드립니다|요청드립니다)', 'korean_request'),
            (r'([^\n\.]{10,80})\s*(확인|검토|처리|진행)\s*(해주세요|부탁|필요)', 'korean_action'),
            (r'(please|kindly)\s+([^\n\.]{10,80})', 'english_request'),
            (r'([^\n\.]{10,80})\s+(please|kindly)', 'english_request_after'),
            (r'(could you|can you|would you)\s+([^\n\.]{10,80})', 'english_question'),
        ]
        
        for pattern, pattern_type in task_patterns:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                if pattern_type == 'english_request':
                    task_name = match.group(2).strip()
                elif pattern_type == 'english_request_after':
                    task_name = match.group(1).strip()
                elif pattern_type == 'english_question':
                    task_name = match.group(2).strip()
                else:
                    task_name = match.group(1).strip()
                
                if len(task_name) > 10 and not self._is_meaningless_text(task_name):
                    clean_title = self._clean_task_title(task_name)
                    
                    task = {
                        'id': base_timestamp + counter_start + len(tasks),
                        'type': 'task',
                        'title': clean_title,
                        'description': f"Task requested by {sender}",
                        'date': None,
                        'time': None,
                        'priority': 'medium',
                        'status': 'pending',
                        'editable_date': True,
                        'source_email': {
                            'from': sender,
                            'subject': email_subject,
                            'date': email_date,
                            'type': 'task_request'
                        }
                    }
                    tasks.append(task)
                    print(f"[📋 Task extracted] {clean_title} (ID: {task['id']})")
                    
                    if len(tasks) >= 3:
                        break
        
        return tasks
    
    def _extract_events(self, text, sender, email_date, email_subject, base_timestamp, counter_start):
        """Extract events"""
        events = []
        
        for keyword in self.todo_keywords['event']:
            if keyword.lower() in text.lower():
                event_title = self._generate_smart_title(text, keyword, email_subject, 'event')
                
                event = {
                    'id': base_timestamp + counter_start + len(events),
                    'type': 'event',
                    'title': event_title,
                    'description': f"{keyword} announced by {sender}",
                    'date': self._extract_smart_date(text) or '2024-12-29',
                    'time': self._extract_smart_time(text) or '18:00',
                    'priority': 'medium',
                    'status': 'pending',
                    'editable_date': True,
                    'source_email': {
                        'from': sender,
                        'subject': email_subject,
                        'date': email_date,
                        'type': 'event_notification'
                    }
                }
                events.append(event)
                print(f"[🎉 Event extracted] {event_title} (ID: {event['id']})")
                break
        
        return events
    
    def _generate_smart_title(self, text, keyword, email_subject, todo_type):
        """Generate a smart title"""
        # 1. Use the email subject if it contains the keyword
        if keyword.lower() in email_subject.lower():
            return email_subject[:60]
        
        # 2. Find the sentence around the keyword in the body
        sentences = text.split('.')
        for sentence in sentences:
            if keyword.lower() in sentence.lower() and len(sentence.strip()) > 10:
                clean_sentence = sentence.strip()
                if len(clean_sentence) > 60:
                    clean_sentence = clean_sentence[:60] + "..."
                return clean_sentence
        
        # 3. Generate a default title
        type_names = {
            'meeting': 'Meeting',
            'deadline': 'Deadline',
            'task': 'Task',
            'event': 'Event'
        }
        
        base_name = type_names.get(todo_type, 'Todo')
        return f"{base_name}: {email_subject[:40]}"
    
    def _extract_smart_date(self, text):
        """Smart date extraction"""
        # Korean date patterns
        for pattern in self.date_patterns:
            match = re.search(pattern, text)
            if match:
                try:
                    if len(match.groups()) == 3:  # year/month/day
                        year, month, day = match.groups()
                        return f"{year}-{month.zfill(2)}-{day.zfill(2)}"
                    elif len(match.groups()) == 2:  # month/day
                        month, day = match.groups()
                        year = datetime.now().year
                        return f"{year}-{month.zfill(2)}-{day.zfill(2)}"
                except:
                    continue
        
        # Relative dates
        today = datetime.now()
        if '오늘' in text:
            return today.strftime('%Y-%m-%d')
        elif '내일' in text:
            return (today + timedelta(days=1)).strftime('%Y-%m-%d')
        elif '다음주' in text:
            return (today + timedelta(days=7)).strftime('%Y-%m-%d')
        
        return None
    
    def _extract_smart_time(self, text):
        """Smart time extraction"""
        for pattern in self.time_patterns:
            match = re.search(pattern, text)
            if match:
                if '오전' in pattern:
                    hour = int(match.group(1))
                    return f"{hour:02d}:00"
                elif '오후' in pattern:
                    hour = int(match.group(1))
                    if hour != 12:
                        hour += 12
                    return f"{hour:02d}:00"
                elif ':' in match.group(0):
                    return match.group(0)
                else:
                    hour = int(match.group(1))
                    minute = match.group(2) if len(match.groups()) > 1 and match.group(2) else "00"
                    return f"{hour:02d}:{minute.zfill(2)}"
        
        return None
    
    def _is_meaningless_text(self, text):
        """Check whether text is meaningless"""
        meaningless_patterns = [
            r'^[^a-zA-Z가-힣]*$',  # no letters
            r'^(please|kindly|확인|검토|처리)$',  # single keyword only
            r'^.{1,5}$',  # too short
        ]
        
        for pattern in meaningless_patterns:
            if re.match(pattern, text.strip(), re.IGNORECASE):
                return True
        
        return False
    
    def _clean_task_title(self, title):
        """Clean up todo title"""
        remove_words = ['해주세요', '부탁드립니다', '요청드립니다', 'please', 'kindly']
        
        clean_title = title
        for word in remove_words:
            clean_title = clean_title.replace(word, '').strip()
        
        # Capitalize first letter (for English)
        if clean_title and clean_title[0].isalpha():
            clean_title = clean_title[0].upper() + clean_title[1:]
        
        # Length limit
        if len(clean_title) > 60:
            clean_title = clean_title[:60] + "..."
        
        return clean_title
    
    def _deduplicate_todos(self, todos):
        """Deduplicate - more accurate duplicate check using title and type"""
        seen_todos = set()
        unique_todos = []
        
        for todo in todos:
            # More accurate duplicate check combining title and type
            todo_key = f"{todo['title'].lower().strip()}_{todo['type']}"
            
            if todo_key not in seen_todos:
                seen_todos.add(todo_key)
                unique_todos.append(todo)
            else:
                print(f"[🗑️ Duplicate removed] {todo['title']} ({todo['type']})")
        
        return unique_todos
    
    def _assign_priority(self, todos):
        """Set priority automatically"""
        for todo in todos:
            # Keyword-based priority
            if todo['type'] == 'deadline':
                todo['priority'] = 'high'
            elif todo['type'] == 'meeting':
                todo['priority'] = 'high'
            elif '긴급' in todo['title'] or 'urgent' in todo['title'].lower():
                todo['priority'] = 'high'
            elif todo['type'] == 'event':
                todo['priority'] = 'medium'
            else:
                todo['priority'] = 'low'
            
            # Adjust priority based on date
            if todo['date']:
                try:
                    todo_date = datetime.fromisoformat(todo['date'].replace('Z', '+00:00')).replace(tzinfo=None)
                    days_until = (todo_date - datetime.now()).days
                    
                    if days_until <= 1:  # today/tomorrow
                        todo['priority'] = 'high'
                    elif days_until <= 3:  # within 3 days
                        if todo['priority'] == 'low':
                            todo['priority'] = 'medium'
                except:
                    pass
        
        return todos
    
    def extract_dates_from_text(self, text):
        """Extract dates from text"""
        dates = []
        
        for pattern in self.date_patterns:
            matches = re.finditer(pattern, text)
            for match in matches:
                try:
                    date_str = match.group(0)
                    parsed_date = self._parse_korean_date(date_str)
                    
                    if parsed_date:
                        dates.append({
                            'original_text': date_str,
                            'parsed_date': parsed_date.isoformat(),
                            'confidence': 0.8
                        })
                except Exception:
                    continue
        
        return dates
    
    def extract_times_from_text(self, text):
        """Extract times from text"""  
        times = []
        
        for pattern in self.time_patterns:
            matches = re.finditer(pattern, text)
            for match in matches:
                try:
                    time_str = match.group(0)
                    parsed_time = self._parse_korean_time(time_str)
                    
                    if parsed_time:
                        times.append({
                            'original_text': time_str,
                            'parsed_time': parsed_time,
                            'confidence': 0.8
                        })
                except Exception:
                    continue
        
        return times
    
    def _parse_korean_date(self, date_str):
        """Convert a Korean date string to datetime"""
        try:
            # Handle relative dates
            today = datetime.now()
            
            if '오늘' in date_str:
                return today
            elif '내일' in date_str:
                return today + timedelta(days=1)
            elif '모레' in date_str:
                return today + timedelta(days=2)
            elif '다음주' in date_str:
                return today + timedelta(days=7)
            
            # Handle numeric dates
            korean_date_match = re.search(r'(\d{4})?년?\s*(\d{1,2})월\s*(\d{1,2})일', date_str)
            if korean_date_match:
                year = korean_date_match.group(1) or today.year
                month = int(korean_date_match.group(2))
                day = int(korean_date_match.group(3))
                return datetime(int(year), month, day)
            
            # Use dateutil (if available)
            if DATEUTIL_AVAILABLE:
                return dateutil.parser.parse(date_str, fuzzy=True)
            
            return None
            
        except Exception as e:
            return None
    
    def _parse_korean_time(self, time_str):
        """Parse a Korean time string"""
        try:
            # Handle AM/PM
            if '오전' in time_str:
                hour_match = re.search(r'(\d{1,2})시', time_str)
                if hour_match:
                    hour = int(hour_match.group(1))
                    return f"{hour:02d}:00"
            
            elif '오후' in time_str:
                hour_match = re.search(r'(\d{1,2})시', time_str)
                if hour_match:
                    hour = int(hour_match.group(1))
                    if hour != 12:
                        hour += 12
                    return f"{hour:02d}:00"
            
            # 24-hour format
            time_match = re.search(r'(\d{1,2}):(\d{2})', time_str)
            if time_match:
                return f"{int(time_match.group(1)):02d}:{time_match.group(2)}"
            
            return None
            
        except Exception as e:
            return None
    
    def get_todo_stats(self, todos):
        """Generate todo statistics"""
        stats = {
            'total': len(todos),
            'by_type': {},
            'by_priority': {},
            'by_status': {},
            'upcoming': 0,
            'overdue': 0
        }
        
        today = datetime.now().date()
        
        for todo in todos:
            # Stats by type
            todo_type = todo.get('type', 'unknown')
            stats['by_type'][todo_type] = stats['by_type'].get(todo_type, 0) + 1
            
            # Stats by priority
            priority = todo.get('priority', 'low')
            stats['by_priority'][priority] = stats['by_priority'].get(priority, 0) + 1
            
            # Stats by status
            status = todo.get('status', 'pending')
            stats['by_status'][status] = stats['by_status'].get(status, 0) + 1
            
            # Date-based stats
            if todo.get('date'):
                try:
                    todo_date = datetime.fromisoformat(todo['date']).date()
                    if todo_date >= today:
                        stats['upcoming'] += 1
                    else:
                        stats['overdue'] += 1
                except:
                    pass
        
        return stats