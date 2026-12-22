# models/tables.py
from db.database import db
from datetime import datetime
import json

class User(db.Model):
    __tablename__ = 'user'
    email = db.Column(db.String(100), primary_key=True)

class Mail(db.Model):
    __tablename__ = 'mails'
    user_email = db.Column(db.String(100), db.ForeignKey('user.email'), primary_key=True)
    mail_id = db.Column(db.String(255), primary_key=True)
    subject = db.Column(db.Text)
    from_ = db.Column("from", db.String(255))
    body = db.Column(db.Text)
    raw_message = db.Column(db.Text)
    date = db.Column(db.DateTime)
    summary = db.Column(db.Text)
    tag = db.Column(db.String(50))
    classification = db.Column(db.Text)
    attachments_data = db.Column(db.Text)
    mail_type = db.Column(db.String(10), default='inbox')  # 'inbox' or 'sent'

class Todo(db.Model):
    __tablename__ = 'todo'
    todo_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_email = db.Column(db.String(100), db.ForeignKey('user.email'), nullable=False)
    title = db.Column(db.String(255), nullable=False)
    type = db.Column(db.String(50), nullable=False)
    event = db.Column(db.Text)
    date = db.Column(db.Date)
    time = db.Column(db.String(10))
    priority = db.Column(db.String(20), default='medium')
    status = db.Column(db.String(20), default='pending')
    mail_id = db.Column(db.String(255))


class Chatbot(db.Model):
    """Stores learned command patterns"""
    __tablename__ = 'chatbot'
    
    id = db.Column(db.Integer, primary_key=True)
    user_email = db.Column(db.String(100), db.ForeignKey('user.email'), nullable=False)
    command = db.Column(db.Text, nullable=False)          # raw user input
    intent = db.Column(db.String(50), nullable=False)     # handling method
    keywords = db.Column(db.Text)                         # JSON: supports 6 keywords
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    use_count = db.Column(db.Integer, default=1)          # usage count
    
    def get_keywords_dict(self):
        """Return keywords JSON as a dict"""
        if self.keywords:
            try:
                return json.loads(self.keywords)
            except:
                return {}
        return {}
    
    def set_keywords_dict(self, keywords_dict):
        """Save a dict as keywords JSON"""
        self.keywords = json.dumps(keywords_dict, ensure_ascii=False)
    
    def to_dict(self):
        return {
            'id': self.id,
            'command': self.command,
            'intent': self.intent,
            'keywords': self.get_keywords_dict(),
            'use_count': self.use_count,
            'created_at': self.created_at.isoformat()
        }
    
    def __repr__(self):
        return f'<Chatbot "{self.command}" -> {self.intent}>'


class UserSettings(db.Model):
    """Hierarchical settings model (category-subcategory structure)"""
    __tablename__ = 'user_settings'
    
    id = db.Column(db.Integer, primary_key=True)
    user_email = db.Column(db.String(255), db.ForeignKey('user.email'), nullable=False)
    category = db.Column(db.String(50), nullable=False)  # GENERAL, MY_EMAIL
    subcategory = db.Column(db.String(50), nullable=False)  # READ, WRITE, AUTO_CLASSIFICATION, etc.
    settings_data = db.Column(db.JSON, default=dict)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Composite unique key (each user's category-subcategory pair is unique)
    __table_args__ = (
        db.UniqueConstraint('user_email', 'category', 'subcategory', name='unique_user_category_subcategory'),
    )
    
    def __repr__(self):
        return f'<UserSettings {self.user_email} - {self.category}/{self.subcategory}>'
    
    def to_dict(self):
        return {
            'id': self.id,
            'user_email': self.user_email,
            'category': self.category,
            'subcategory': self.subcategory,
            'settings': self.settings_data,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
    
    @classmethod
    def get_or_create(cls, user_email, category, subcategory):
        """Get or create settings for a given category/subcategory"""
        settings = cls.query.filter_by(
            user_email=user_email,
            category=category,
            subcategory=subcategory
        ).first()
        
        if not settings:
            settings = cls(
                user_email=user_email,
                category=category,
                subcategory=subcategory,
                settings_data=cls.get_default_settings(category, subcategory)
            )
            db.session.add(settings)
            db.session.commit()
        return settings
    
    @classmethod
    def get_default_settings(cls, category, subcategory):
        """Default settings per category"""
        # New detailed settings structure
        defaults = {
            'GENERAL': {
                'READ': {
                    # Mail fetch settings
                    'gmailFetchCount': 5,
                    'itemsPerPage': 10
                },
                'WRITE': {
                    # Default font
                    'fontFamily': 'system',
                    'fontSize': '14px',
                    # Sender info
                    'senderName': ''
                },
                'THEME': {
                    # Theme settings
                    'appearance': 'light'
                }
            },
            'MY_EMAIL': {
                'SIGNATURE_MANAGEMENT': {
                    'signatures': [
                        # Add one default signature
                        {
                            'id': 1,
                            'name': 'Default signature',
                            'content': '',
                            'html_content': '',
                            'is_html': False,
                            'created_at': None,
                            'updated_at': None
                        }
                    ],
                    'next_id': 2  # next signature ID
                }
            }
        }
        
        return defaults.get(category, {}).get(subcategory, {})
    
    @classmethod
    def get_user_all_settings(cls, user_email):
        """Get all settings for a user"""
        settings = cls.query.filter_by(user_email=user_email).all()
        
        print(f"[💾 DB] Saved settings record count for {user_email}: {len(settings)}")
        for setting in settings:
            print(f"[💾 DB] {setting.category}/{setting.subcategory}: {setting.settings_data}")
        
        result = {
            'GENERAL': {},
            'MY_EMAIL': {}
        }
        
        for setting in settings:
            if setting.category in result:
                result[setting.category][setting.subcategory] = setting.settings_data
        
        # Fill missing settings with defaults (merge with existing settings)
        for category in ['GENERAL', 'MY_EMAIL']:
            for subcategory in cls.get_subcategories(category):
                default_settings = cls.get_default_settings(category, subcategory)
                if subcategory not in result[category]:
                    # Use defaults if subcategory is missing
                    result[category][subcategory] = default_settings
                else:
                    # Merge with defaults if subcategory exists (saved values take precedence)
                    stored_settings = result[category][subcategory]
                    merged_settings = default_settings.copy()
                    
                    # Overwrite defaults with saved values (non-None only)
                    for key, value in stored_settings.items():
                        if value is not None:
                            merged_settings[key] = value
                    
                    result[category][subcategory] = merged_settings
        
        return result
    
    @classmethod
    def get_subcategories(cls, category):
        """List subcategories per category"""
        subcategories = {
            'GENERAL': ['READ', 'WRITE', 'THEME'],
            'MY_EMAIL': ['SIGNATURE_MANAGEMENT']
        }
        return subcategories.get(category, [])
    
    def update_settings(self, data):
        """Update settings (reassign dict so SQLAlchemy tracks JSON column changes)"""
        merged = dict(self.settings_data) if isinstance(self.settings_data, dict) else {}
        merged.update(data)
        self.settings_data = merged
        self.updated_at = datetime.utcnow()
        db.session.commit()
        return True


class RuntimeConfig(db.Model):
    """Persisted active AI runtime configuration (singleton row id=1)."""
    __tablename__ = 'runtime_config'

    id = db.Column(db.Integer, primary_key=True, default=1)
    provider = db.Column(db.String(50), nullable=False, default='auto')
    model = db.Column(db.String(255), nullable=False, default='')
    base_url = db.Column(db.String(500), nullable=False, default='')
    non_thinking = db.Column(db.Boolean, nullable=False, default=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'provider': self.provider,
            'model': self.model,
            'base_url': self.base_url,
            'non_thinking': bool(self.non_thinking),
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class ChatMessage(db.Model):
    """Persistent agent/user timeline messages (supports proactive briefings & watch alerts)."""
    __tablename__ = 'chat_messages'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_email = db.Column(db.String(255), nullable=False, index=True)
    sender = db.Column(db.String(20), nullable=False, default='agent')  # 'user' or 'agent'
    kind = db.Column(db.String(30), nullable=False, default='chat')     # 'chat', 'briefing', 'watch_alert'
    content = db.Column(db.Text, nullable=False)
    metadata_json = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=lambda: __import__('utils.auth_utils', fromlist=['utc_now']).utc_now())

    def to_dict(self):
        metadata = {}
        if self.metadata_json:
            try:
                metadata = json.loads(self.metadata_json)
            except Exception:
                metadata = {}
        return {
            'id': self.id,
            'user_email': self.user_email,
            'sender': self.sender,
            'kind': self.kind,
            'content': self.content,
            'metadata': metadata,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class AgentRule(db.Model):
    """User-defined proactive watch & scheduled briefing rules."""
    __tablename__ = 'agent_rules'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_email = db.Column(db.String(255), nullable=False, index=True)
    rule_type = db.Column(db.String(30), nullable=False)  # 'watch' or 'schedule'
    name = db.Column(db.String(255), nullable=False)
    condition_json = db.Column(db.Text, nullable=False, default='{}')
    enabled = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=lambda: __import__('utils.auth_utils', fromlist=['utc_now']).utc_now())
    last_triggered_at = db.Column(db.DateTime, nullable=True)

    def get_condition(self):
        try:
            return json.loads(self.condition_json) if self.condition_json else {}
        except Exception:
            return {}

    def to_dict(self):
        return {
            'id': self.id,
            'user_email': self.user_email,
            'rule_type': self.rule_type,
            'name': self.name,
            'condition': self.get_condition(),
            'enabled': bool(self.enabled),
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'last_triggered_at': self.last_triggered_at.isoformat() if self.last_triggered_at else None,
        }
