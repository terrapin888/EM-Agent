"""
Automatic mail deletion service
"""
from datetime import timedelta
from db.tables import UserSettings, Mail
from db.database import db
from sqlalchemy import and_
from utils.auth_utils import utc_now

class MailCleanupService:
    """Automatic mail deletion service"""
    
    @staticmethod
    def get_deletion_settings(user_email):
        """Get mail deletion settings"""
        try:
            print(f"[🗑️ Cleanup] fetching mail deletion settings for {user_email}")
            settings = UserSettings.get_or_create(user_email, 'MY_EMAIL', 'MAIL_DELETE')
            print(f"[🗑️ Cleanup] settings fetched: {settings.settings_data}")
            return {
                'success': True,
                'settings': settings.settings_data
            }
        except Exception as e:
            print(f"[❌ Cleanup] failed to fetch settings: {e}")
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def update_deletion_settings(user_email, settings_data):
        """Update mail deletion settings"""
        try:
            print(f"[🗑️ Cleanup] updating mail deletion settings for {user_email}")
            settings = UserSettings.get_or_create(user_email, 'MY_EMAIL', 'MAIL_DELETE')
            settings.settings_data.update(settings_data)
            settings.updated_at = utc_now()
            
            db.session.commit()
            print(f"[✅ Cleanup] mail deletion settings updated")
            
            return {
                'success': True,
                'message': 'Mail deletion settings updated.'
            }
        except Exception as e:
            print(f"[❌ Cleanup] failed to update settings: {e}")
            db.session.rollback()
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def get_period_days(period_setting):
        """Convert period setting to number of days"""
        period_map = {
            '1 week': 7,
            '2 weeks': 14,
            '1 month': 30,
            '3 months': 90,
            '6 months': 180,
            '1 year': 365
        }
        return period_map.get(period_setting, 7)
    
    @staticmethod
    def cleanup_old_mails(user_email):
        """Run automatic deletion of old mails"""
        try:
            print(f"[🗑️ Cleanup] starting automatic deletion of old mails for {user_email}")
            settings_result = MailCleanupService.get_deletion_settings(user_email)
            if not settings_result['success']:
                return settings_result
            
            settings = settings_result['settings']
            period_days = MailCleanupService.get_period_days(settings.get('periodSetting', '1 week'))
            cutoff_date = utc_now() - timedelta(days=period_days)
            
            print(f"[🗑️ Cleanup] cutoff date: {cutoff_date} ({period_days} days ago)")
            
            deleted_counts = {
                'sent': 0,
                'spam': 0,
                'trash': 0
            }
            
            # Auto-delete sent mailbox
            if settings.get('autoDeleteSentMail', False):
                sent_mails = Mail.query.filter(
                    and_(
                        Mail.user_email == user_email,
                        Mail.mail_type == 'sent',
                        Mail.date < cutoff_date
                    )
                ).all()
                
                for mail in sent_mails:
                    db.session.delete(mail)
                deleted_counts['sent'] = len(sent_mails)
                print(f"[🗑️ Cleanup] {len(sent_mails)} sent mails scheduled for deletion")
            
            # Auto-delete spam mailbox
            if settings.get('autoDeleteSpamMail', False):
                spam_mails = Mail.query.filter(
                    and_(
                        Mail.user_email == user_email,
                        Mail.classification == 'spam mail.',
                        Mail.date < cutoff_date
                    )
                ).all()
                
                for mail in spam_mails:
                    db.session.delete(mail)
                deleted_counts['spam'] = len(spam_mails)
                print(f"[🗑️ Cleanup] {len(spam_mails)} spam mails scheduled for deletion")
            
            # Auto-delete trash mails
            if settings.get('autoDeleteTrashMail', False):
                trash_mails = Mail.query.filter(
                    and_(
                        Mail.user_email == user_email,
                        Mail.tag == 'trash',
                        Mail.date < cutoff_date
                    )
                ).all()
                
                for mail in trash_mails:
                    db.session.delete(mail)
                deleted_counts['trash'] = len(trash_mails)
                print(f"[🗑️ Cleanup] {len(trash_mails)} trash mails scheduled for deletion")
            
            db.session.commit()
            print(f"[✅ Cleanup] automatic deletion complete")
            
            return {
                'success': True,
                'deleted_counts': deleted_counts,
                'message': f"Automatic deletion complete: {deleted_counts['sent']} sent, {deleted_counts['spam']} spam, {deleted_counts['trash']} trash"
            }
            
        except Exception as e:
            print(f"[❌ Cleanup] automatic deletion failed: {e}")
            db.session.rollback()
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def preview_cleanup(user_email):
        """Preview number of mails to be deleted"""
        try:
            print(f"[👀 Cleanup] previewing number of mails to be deleted for {user_email}")
            settings_result = MailCleanupService.get_deletion_settings(user_email)
            if not settings_result['success']:
                return settings_result
            
            settings = settings_result['settings']
            period_days = MailCleanupService.get_period_days(settings.get('periodSetting', '1 week'))
            cutoff_date = utc_now() - timedelta(days=period_days)
            
            preview_counts = {
                'sent': 0,
                'spam': 0,
                'trash': 0
            }
            
            # Expected deletions in sent mailbox
            if settings.get('autoDeleteSentMail', False):
                preview_counts['sent'] = Mail.query.filter(
                    and_(
                        Mail.user_email == user_email,
                        Mail.mail_type == 'sent',
                        Mail.date < cutoff_date
                    )
                ).count()
            
            # Expected deletions in spam mailbox
            if settings.get('autoDeleteSpamMail', False):
                preview_counts['spam'] = Mail.query.filter(
                    and_(
                        Mail.user_email == user_email,
                        Mail.classification == 'spam mail.',
                        Mail.date < cutoff_date
                    )
                ).count()
            
            # Expected deletions in trash
            if settings.get('autoDeleteTrashMail', False):
                preview_counts['trash'] = Mail.query.filter(
                    and_(
                        Mail.user_email == user_email,
                        Mail.tag == 'trash',
                        Mail.date < cutoff_date
                    )
                ).count()
            
            print(f"[👀 Cleanup] preview complete: {preview_counts}")
            
            return {
                'success': True,
                'preview_counts': preview_counts,
                'cutoff_date': cutoff_date.isoformat(),
                'period_days': period_days
            }
            
        except Exception as e:
            print(f"[❌ Cleanup] preview failed: {e}")
            return {'success': False, 'error': str(e)}