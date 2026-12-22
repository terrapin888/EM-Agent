"""
Usage monitoring service
"""
from datetime import timedelta
from sqlalchemy import and_, func
from db.tables import Mail, UserSettings
from db.database import db
from utils.auth_utils import utc_now

class UsageService:
    """Usage monitoring service"""
    
    @staticmethod
    def calculate_mail_storage_usage(user_email):
        """Calculate mail storage usage"""
        try:
            print(f"[📊 Usage] calculating mail storage usage for {user_email}")
            
            # Fetch all mails for the user
            mails = Mail.query.filter_by(user_email=user_email).all()
            
            total_size_bytes = 0
            total_count = 0
            
            for mail in mails:
                # Calculate mail body size
                if mail.body:
                    total_size_bytes += len(mail.body.encode('utf-8'))
                if mail.subject:
                    total_size_bytes += len(mail.subject.encode('utf-8'))
                if mail.raw_message:
                    total_size_bytes += len(mail.raw_message.encode('utf-8'))
                
                total_count += 1
            
            # Convert to MB
            total_size_mb = total_size_bytes / (1024 * 1024)
            
            print(f"[📊 Usage] {total_count} mails total, {total_size_mb:.2f}MB used")
            
            return {
                'success': True,
                'total_count': total_count,
                'total_size_bytes': total_size_bytes,
                'total_size_mb': round(total_size_mb, 2)
            }
        except Exception as e:
            print(f"[❌ Usage] failed to calculate storage usage: {e}")
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def get_usage_statistics(user_email):
        """Get overall usage statistics"""
        try:
            print(f"[📊 Usage] starting usage stats calculation for {user_email}")
            
            # Mail storage usage
            storage_result = UsageService.calculate_mail_storage_usage(user_email)
            if not storage_result['success']:
                return storage_result
            
            # Mail stats for the last 30 days
            thirty_days_ago = utc_now() - timedelta(days=30)
            recent_mails = Mail.query.filter(
                and_(
                    Mail.user_email == user_email,
                    Mail.date >= thirty_days_ago
                )
            ).all()
            
            # Stats by classification
            classification_data = {}
            for mail in recent_mails:
                classification = mail.classification or 'unknown'
                classification_data[classification] = classification_data.get(classification, 0) + 1
            
            # Get usage settings
            settings_result = UserSettings.get_or_create(user_email, 'MY_EMAIL', 'USAGE')
            quota_warning = settings_result.settings_data.get('quotaWarning', 80) if settings_result else 80
            
            # Allocated quota (e.g. 1GB)
            allocated_quota_mb = 1024  # 1GB
            usage_percentage = min(100, (storage_result['total_size_mb'] / allocated_quota_mb) * 100)
            
            print(f"[📊 Usage] usage rate: {usage_percentage:.1f}% ({storage_result['total_size_mb']:.2f}MB / {allocated_quota_mb}MB)")
            
            return {
                'success': True,
                'storage': {
                    'total_count': storage_result['total_count'],
                    'total_size_bytes': storage_result['total_size_bytes'],
                    'total_size_mb': storage_result['total_size_mb'],
                    'allocated_quota_mb': allocated_quota_mb,
                    'used_mb': storage_result['total_size_mb'],
                    'usage_percentage': round(usage_percentage, 1),
                    'quota_warning_threshold': quota_warning,
                    'remaining_mb': max(0, allocated_quota_mb - storage_result['total_size_mb'])
                },
                'recent_activity': {
                    'thirty_day_count': len(recent_mails),
                    'classification_breakdown': classification_data
                }
            }
        except Exception as e:
            print(f"[❌ Usage] failed to calculate usage stats: {e}")
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def get_daily_mail_stats(user_email, days=7):
        """Get daily mail statistics"""
        try:
            print(f"[📊 Usage] daily stats for the last {days} days for {user_email}")
            
            start_date = utc_now() - timedelta(days=days)
            
            # Aggregate mail counts by date
            daily_stats = {}
            for i in range(days):
                current_date = start_date + timedelta(days=i)
                date_str = current_date.strftime('%Y-%m-%d')
                daily_stats[date_str] = 0
            
            # Fetch mails within the period
            mails = Mail.query.filter(
                and_(
                    Mail.user_email == user_email,
                    Mail.date >= start_date
                )
            ).all()
            
            # Count by date
            for mail in mails:
                date_str = mail.date.strftime('%Y-%m-%d')
                if date_str in daily_stats:
                    daily_stats[date_str] += 1
            
            return {
                'success': True,
                'daily_stats': daily_stats,
                'total_period_mails': len(mails)
            }
        except Exception as e:
            print(f"[❌ Usage] failed to calculate daily stats: {e}")
            return {'success': False, 'error': str(e)}