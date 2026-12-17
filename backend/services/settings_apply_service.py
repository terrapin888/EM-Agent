"""
Service that applies settings to the actual email service
"""
from models.tables import UserSettingsV2
from models.db import db

class SettingsApplyService:
    """Settings apply service"""
    
    @staticmethod
    def get_read_settings(user_email):
        """Get read settings"""
        settings = UserSettingsV2.get_or_create(user_email, 'GENERAL', 'READ')
        return settings.settings_data
    
    @staticmethod
    def get_write_settings(user_email):
        """Get write settings"""
        settings = UserSettingsV2.get_or_create(user_email, 'GENERAL', 'WRITE')
        return settings.settings_data
    
    @staticmethod
    def apply_list_view_settings(user_email):
        """Apply list view settings"""
        settings = SettingsApplyService.get_read_settings(user_email)
        
        return {
            'itemsPerPage': settings.get('itemsPerPage', 50),
            'popupInListView': settings.get('popupInListView', False),
            'autoSelectFirstMail': settings.get('autoSelectFirstMail', True)
        }
    
    @staticmethod
    def apply_mail_view_settings(user_email):
        """Apply mail view settings"""
        settings = SettingsApplyService.get_read_settings(user_email)
        
        return {
            'externalContent': 'always',  # always show external content
            'afterAction': settings.get('afterAction', 'toList')
        }
    
    @staticmethod
    def apply_compose_settings(user_email):
        """Apply mail compose settings"""
        settings = SettingsApplyService.get_write_settings(user_email)
        
        compose_settings = {
            'editorType': settings.get('editorType', 'html'),
            'fontFamily': settings.get('fontFamily', 'default'),
            'fontSize': settings.get('fontSize', '14px'),
            'senderEmail': settings.get('senderEmail', user_email),
            'senderName': settings.get('senderName', ''),
            'showInCompose': settings.get('showInCompose', True),
            'includeMe': settings.get('includeMe', 'none'),
            'individualSend': settings.get('individualSend', 'disabled'),
            'previewMode': settings.get('previewMode', 'none'),
            'previewConditions': settings.get('previewConditions', []),
            'delayedSend': settings.get('delayedSend', 'disabled'),
            'delayMinutes': settings.get('delayMinutes', 5)
        }
        
        # Use the user's email if the sender email is empty
        if not compose_settings['senderEmail']:
            compose_settings['senderEmail'] = user_email
            
        return compose_settings
    
    @staticmethod
    def should_preview_mail(user_email, mail_data):
        """Decide whether to preview mail"""
        settings = SettingsApplyService.get_write_settings(user_email)
        preview_mode = settings.get('previewMode', 'none')
        
        if preview_mode == 'none':
            return False
        elif preview_mode == 'all':
            return True
        elif preview_mode == 'important':
            # Important mail check logic
            conditions = settings.get('previewConditions', [])
            
            # Check for important mail (!)
            if 'importantMail' in conditions and mail_data.get('important'):
                return True
            
            # Check for external recipients
            if 'externalRecipient' in conditions:
                recipients = mail_data.get('recipients', [])
                sender_domain = user_email.split('@')[1]
                for recipient in recipients:
                    if '@' in recipient and recipient.split('@')[1] != sender_domain:
                        return True
        
        return False
    
    @staticmethod
    def get_delayed_send_time(user_email):
        """Get delayed send time (minutes)"""
        settings = SettingsApplyService.get_write_settings(user_email)
        
        if settings.get('delayedSend', 'disabled') == 'enabled':
            return settings.get('delayMinutes', 5)
        return 0
    
    @staticmethod
    def should_include_me_in_mail(user_email):
        """Return whether and how to include myself"""
        settings = SettingsApplyService.get_write_settings(user_email)
        include_me = settings.get('includeMe', 'none')
        
        return {
            'include': include_me != 'none',
            'method': include_me  # 'cc', 'bcc', or 'none'
        }
    
    @staticmethod
    def get_signature_settings(user_email):
        """Get signature settings"""
        settings = UserSettingsV2.get_or_create(user_email, 'MY_EMAIL', 'SIGNATURE')
        return settings.settings_data
    
    @staticmethod
    def get_spam_settings(user_email):
        """Get spam settings"""
        settings = UserSettingsV2.get_or_create(user_email, 'MY_EMAIL', 'SPAM_SETTINGS')
        return settings.settings_data
    
    @staticmethod
    def get_auto_classification_settings(user_email):
        """Get auto-classification settings"""
        settings = UserSettingsV2.get_or_create(user_email, 'MY_EMAIL', 'AUTO_CLASSIFICATION')
        return settings.settings_data
    
    @staticmethod
    def after_delete_action(user_email):
        """Get post-delete action"""
        settings = SettingsApplyService.get_read_settings(user_email)
        return settings.get('afterAction', 'toList')
    
    @staticmethod
    def should_show_external_content(user_email):
        """Whether to show external content"""
        # Always show external content, no warning
        return {
            'show': True,
            'confirm': False
        }