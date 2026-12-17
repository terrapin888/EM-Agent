"""
Hierarchical settings management service
"""
from models.tables import UserSettings
from models.db import db
from flask import jsonify
from datetime import datetime

class SettingsService:
    """Hierarchical settings management service"""
    
    def __init__(self):
        self.categories = {
            'GENERAL': ['READ', 'WRITE', 'THEME'],
            'MY_EMAIL': ['SIGNATURE_MANAGEMENT']
        }
    
    def get_all_settings(self, user_email):
        """Get all settings for a user"""
        try:
            print(f"[⚙️ Settings] fetching all settings for {user_email}")
            settings = UserSettings.get_user_all_settings(user_email)
            print(f"[⚙️ Settings] setting categories: {list(settings.keys())}")
            for category, subcategories in settings.items():
                print(f"[⚙️ Settings] {category}: {list(subcategories.keys())}")
            return {
                'success': True,
                'settings': settings
            }
        except Exception as e:
            print(f"[❌ Settings] failed to load all settings: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_category_settings(self, user_email, category):
        """Get all settings for a category"""
        try:
            print(f"[⚙️ Settings] fetching {category} category settings for {user_email}")
            if category not in self.categories:
                return {
                    'success': False,
                    'error': f'Invalid category: {category}'
                }
            
            result = {}
            for subcategory in self.categories[category]:
                setting = UserSettings.get_or_create(user_email, category, subcategory)
                result[subcategory] = setting.settings_data
            
            print(f"[⚙️ Settings] {category} category settings fetched")
            return {
                'success': True,
                'category': category,
                'settings': result
            }
        except Exception as e:
            print(f"[❌ Settings] failed to load category settings: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_specific_settings(self, user_email, category, subcategory):
        """Get settings for a specific category/subcategory"""
        try:
            print(f"[⚙️ Settings] fetching {category}/{subcategory} settings for {user_email}")
            setting = UserSettings.get_or_create(user_email, category, subcategory)
            print(f"[⚙️ Settings] {category}/{subcategory} settings fetched")
            return {
                'success': True,
                'category': category,
                'subcategory': subcategory,
                'settings': setting.settings_data
            }
        except Exception as e:
            print(f"[❌ Settings] failed to load individual settings: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def update_settings(self, user_email, category, subcategory, data):
        """Update settings"""
        try:
            print(f"[⚙️ Settings] {category}/{subcategory} settings update requested for {user_email}")
            print(f"[⚙️ Settings] update data: {data}")
            setting = UserSettings.get_or_create(user_email, category, subcategory)
            setting.update_settings(data)
            
            print(f"[✅ Settings] {category}/{subcategory} settings updated for {user_email}")
            return {
                'success': True,
                'category': category,
                'subcategory': subcategory,
                'settings': setting.settings_data
            }
        except Exception as e:
            print(f"[❌ Settings] failed to update settings: {e}")
            db.session.rollback()
            return {
                'success': False,
                'error': str(e)
            }
    
    def reset_settings(self, user_email, category=None, subcategory=None):
        """Reset settings"""
        try:
            print(f"[🔄 Settings] starting settings reset for {user_email}")
            if category and subcategory:
                # Reset only a specific subcategory
                print(f"[🔄 Settings] resetting {category}/{subcategory}")
                setting = UserSettings.query.filter_by(
                    user_email=user_email,
                    category=category,
                    subcategory=subcategory
                ).first()
                
                if setting:
                    setting.settings_data = UserSettings.get_default_settings(category, subcategory)
                    setting.updated_at = datetime.utcnow()
                    db.session.commit()
                    
            elif category:
                # Reset an entire category
                print(f"[🔄 Settings] resetting entire {category} category")
                for subcat in self.categories.get(category, []):
                    setting = UserSettings.query.filter_by(
                        user_email=user_email,
                        category=category,
                        subcategory=subcat
                    ).first()
                    
                    if setting:
                        setting.settings_data = UserSettings.get_default_settings(category, subcat)
                        setting.updated_at = datetime.utcnow()
                
                db.session.commit()
                
            else:
                # Reset all settings
                print(f"[🔄 Settings] resetting all settings")
                UserSettings.query.filter_by(user_email=user_email).delete()
                db.session.commit()
            
            print(f"[✅ Settings] settings reset complete")
            return {
                'success': True,
                'message': 'Settings reset successfully'
            }
            
        except Exception as e:
            print(f"[❌ Settings] failed to reset settings: {e}")
            db.session.rollback()
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_setting_value(self, user_email, category, subcategory, key):
        """Get a single setting value"""
        try:
            print(f"[⚙️ Settings] fetching {category}/{subcategory}/{key} value for {user_email}")
            setting = UserSettings.get_or_create(user_email, category, subcategory)
            value = setting.settings_data.get(key)
            print(f"[⚙️ Settings] {key} value: {value}")
            return {
                'success': True,
                'value': value
            }
        except Exception as e:
            print(f"[❌ Settings] failed to fetch setting value: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def set_setting_value(self, user_email, category, subcategory, key, value):
        """Set a single setting value"""
        try:
            print(f"[⚙️ Settings] setting {category}/{subcategory}/{key} value for {user_email}: {value}")
            setting = UserSettings.get_or_create(user_email, category, subcategory)
            
            print(f"[📝 Settings] existing settings data: {setting.settings_data}")
            
            if not setting.settings_data:
                setting.settings_data = {}
            
            # SQLAlchemy may not detect changes if the JSON field is mutated directly,
            # so build and assign a new dict
            new_settings_data = setting.settings_data.copy()
            new_settings_data[key] = value
            setting.settings_data = new_settings_data
            setting.updated_at = datetime.utcnow()
            
            print(f"[📝 Settings] settings data to update: {setting.settings_data}")
            
            db.session.commit()
            
            print(f"[✅ Settings] {key} value set")
            return {
                'success': True,
                'message': f'{key} updated successfully'
            }
        except Exception as e:
            print(f"[❌ Settings] failed to set setting value: {e}")
            db.session.rollback()
            return {
                'success': False,
                'error': str(e)
            }