# Simplified settings structure definition
SETTINGS_STRUCTURE = {
    'GENERAL': {
        'READ': {
            'name': 'Read',
            'sections': {
                'EMAIL_FETCH_SETTINGS': {
                    'name': 'Mail fetch settings',
                    'fields': {
                        'gmailFetchCount': {
                            'label': 'Number of emails fetched from Gmail (3-100)',
                            'type': 'number',
                            'default': 5,
                            'min': 3,
                            'max': 100
                        },
                        'itemsPerPage': {
                            'label': 'Emails per page (3-50)',
                            'type': 'number',
                            'default': 10,
                            'min': 3,
                            'max': 50
                        }
                    }
                }
            }
        },
        'WRITE': {
            'name': 'Write',
            'sections': {
                'DEFAULT_FONT': {
                    'name': 'Default font',
                    'fields': {
                        'fontFamily': {
                            'label': 'Font',
                            'type': 'select',
                            'options': [
                                {'value': 'system', 'label': 'System default'},
                                {'value': 'Arial', 'label': 'Arial'},
                                {'value': 'Dotum', 'label': 'Dotum'},
                                {'value': 'Malgun Gothic', 'label': 'Malgun Gothic'},
                                {'value': 'Gulim', 'label': 'Gulim'},
                                {'value': 'Batang', 'label': 'Batang'},
                                {'value': 'Gungsuh', 'label': 'Gungsuh'},
                                {'value': 'Times New Roman', 'label': 'Times New Roman'},
                                {'value': 'Helvetica', 'label': 'Helvetica'},
                                {'value': 'Verdana', 'label': 'Verdana'},
                                {'value': 'Georgia', 'label': 'Georgia'},
                                {'value': 'Courier New', 'label': 'Courier New'}
                            ],
                            'default': 'system'
                        },
                        'fontSize': {
                            'label': 'Size',
                            'type': 'select',
                            'options': [
                                {'value': '10px', 'label': '10px (very small)'},
                                {'value': '11px', 'label': '11px (small)'},
                                {'value': '12px', 'label': '12px (small)'},
                                {'value': '13px', 'label': '13px (normal)'},
                                {'value': '14px', 'label': '14px (normal)'},
                                {'value': '15px', 'label': '15px (large)'},
                                {'value': '16px', 'label': '16px (large)'},
                                {'value': '18px', 'label': '18px (larger)'},
                                {'value': '20px', 'label': '20px (very large)'},
                                {'value': '22px', 'label': '22px (maximum)'}
                            ],
                            'default': '14px'
                        }
                    }
                },
                'SENDER_INFO': {
                    'name': 'Sender name',
                    'fields': {
                        'senderName': {
                            'label': 'Sender name (optional)',
                            'type': 'text',
                            'default': '',
                            'placeholder': 'Your name'
                        }
                    }
                }
            }
        },
        'THEME': {
            'name': 'Theme',
            'sections': {
                'APPEARANCE': {
                    'name': 'Display theme',
                    'fields': {
                        'appearance': {
                            'label': 'Theme mode',
                            'type': 'radio',
                            'options': [
                                {'value': 'light', 'label': '☀️ Light mode'},
                                {'value': 'dark', 'label': '🌙 Dark mode'},
                                {'value': 'auto', 'label': '🔄 Follow system setting'}
                            ],
                            'default': 'light'
                        }
                    }
                }
            }
        }
    },
    'MY_EMAIL': {
        'SIGNATURE_MANAGEMENT': {
            'name': 'Signature management',
            'sections': {
                'SIGNATURE_ADD': {
                    'name': 'Signature management',
                    'fields': {
                        'signatures': {
                            'label': 'Add signature',
                            'type': 'signature_list',
                            'default': []
                        }
                    }
                }
            }
        }
    }
}

def get_default_settings():
    """Extract all default settings"""
    defaults = {}
    
    for category, category_data in SETTINGS_STRUCTURE.items():
        defaults[category] = {}
        for subcategory, subcategory_data in category_data.items():
            defaults[category][subcategory] = {}
            if 'sections' in subcategory_data:
                for section_key, section_data in subcategory_data['sections'].items():
                    for field_key, field_data in section_data['fields'].items():
                        defaults[category][subcategory][field_key] = field_data.get('default')
    
    return defaults

def get_field_info(category, subcategory, field_name):
    """Get info for a specific field"""
    if category in SETTINGS_STRUCTURE:
        if subcategory in SETTINGS_STRUCTURE[category]:
            subcategory_data = SETTINGS_STRUCTURE[category][subcategory]
            if 'sections' in subcategory_data:
                for section_data in subcategory_data['sections'].values():
                    if field_name in section_data['fields']:
                        return section_data['fields'][field_name]
    return None